# Platform, architecture and Runtime Identifier in Zou

[Français](platform-runtime-interaction-fr.md)

This document describes the interactions between MSBuild properties and Zou agents. Results depend on the project, import order, framework and properties already defined during evaluation. Examples assume the project imports the indicated Zou files.

## Overview

| Stage | Main file | Role |
| --- | --- | --- |
| Platform and architecture | [`Boot.Platform.props`](../Boot.Platform.props) | Determines `Platform` and `RuntimePlatform` and checks consistency with the input RID. |
| OS selection | [`Boot.CrossBuild.props`](../Boot.CrossBuild.props) | Calculates `BuildWin`, `BuildOsx` and `BuildLinux`, notably from `CrossBuild` and the architecture. |
| RID and folders | [`Boot.Runtime.props`](../Boot.Runtime.props) | Depending on project type, constructs a host RID or per-OS runtime items. |
| Redistribution | [`Redist.props`](../Redist.props) and `Redist.*.targets` | Determine output layout and frameworks used for redistribution. |

### Example combinations

These examples assume no other property changes the results.

| Inputs | Result |
| --- | --- |
| `Platform=Win32` | `RuntimePlatform=x86`. |
| `Platform=arm64` | `RuntimePlatform=arm64`; an ordinary project without an explicit RID gets a host RID, for example `win-arm64` on Windows. |
| Empty `Platform`, `RuntimeIdentifier=linux-x64` | `Platform=x64` and `RuntimePlatform=x64`; the supplied RID is retained, except notably for `netstandard`. |
| `Platform=AnyCPU`, `RuntimeIdentifier=win-arm64` | `Platform` remains `AnyCPU`; `RuntimePlatform` becomes `arm64`. |
| `Platform=AnyCPU`, `RuntimePlatform=x64`, `RuntimeIdentifier=win-arm64` | Error `ZOU1009`: incompatible architectures. |
| `Platform=x64`, `RuntimeIdentifier=win-arm64` | Error `ZOU1006`: incompatible architectures. |
| `TargetFramework=net8.0-windows`, `RuntimeIdentifier=linux-x64` | Error `ZOU1010`: a Windows TFM cannot be published with a non-Windows RID. |
| Agent, `CrossBuild=true`, no platform, architecture or RID | `Platform=x64` and `RuntimePlatform=x64`; Windows, macOS and Linux are selected. |
| Agent, `CrossBuild=true`, `Platform=arm64` | Windows, macOS and Linux are selected. |
| Agent, `CrossBuild=true`, `Platform=x86` | Windows is selected; macOS and Linux are not. |
| Agent, `CrossBuild=true`, `Platform=AnyCPU`, `RuntimeIdentifier=linux-x64` | `RuntimePlatform=x64`; Windows, macOS and Linux are selected. |
| Agent, `CrossBuild=true`, `Platform=AnyCPU`, no `RuntimePlatform` or recognized RID architecture | Error `ZOU1008`. |

## Concepts

| Name | Role |
| --- | --- |
| `Platform` | The MSBuild project or solution configuration platform, e.g. `x64`, `arm64`, `Win32` or `AnyCPU`. |
| `PlatformTarget` | The .NET compilation target; it is not the same property as `Platform`. |
| `RuntimePlatform` | Architecture used by Zou scripts to calculate runtimes and organize redistribution. |
| `RuntimeIdentifier` (RID) | Target runtime identifier, e.g. `win-arm64` or `linux-x64`. |
| `RuntimeIdentifiers` | List of RIDs declared by the project; not itself a request to build each one. |
| `RuntimeOs` and `RuntimeFolder` | Properties or metadata used by Zou for OSes and redistribution folders. |

```text
Platform ────────────────┐
                         ├─> RuntimePlatform ─> RID and folders
RuntimeIdentifier ───────┘                      depending on project type
```

When `Platform` is empty, a recognized RID can determine `Platform` and `RuntimePlatform`. With `AnyCPU` or `Any CPU`, it can determine `RuntimePlatform` without changing `Platform`. A concrete platform remains authoritative and must agree with the RID architecture.

### Agent default

Before C++ imports and runtime calculation, `Agent.prolog.props` chooses `Platform=x64` when `Platform`, `RuntimePlatform` and `RuntimeIdentifier` are all empty. This also applies to forward agents. A project can choose another default by setting `ZouDefaultPlatform` **before** the agent import:

```xml
<PropertyGroup>
  <ZouDefaultPlatform>arm64</ZouDefaultPlatform>
</PropertyGroup>
<Import Project="..\zou\Generic.Forward.props" />
```

An existing platform, runtime architecture or RID prevents this default from being applied. Changing the platform after importing the agent does not automatically recalculate runtime items already evaluated.

### Current project and children

`$(Platform)` and `$(RuntimePlatform)` describe the current project; for example, conditions may use them to select children. `%(ImportProject.Platform)`, `%(ImportProject.RuntimePlatform)` and `%(ImportProject.RuntimeIdentifier)` metadata define a child invocation's context and override inherited parent values, including command-line options.

```xml
<ImportProject Include="child.msbuildproj">
  <Platform>x86</Platform>
  <!-- Opt in to the platform requested from the parent. -->
  <Platform Condition="'$(UseRequestedPlatform)' == 'true'">$(Platform)</Platform>
</ImportProject>
```

Without explicit metadata, the child inherits the parent's context. A concrete platform determines its architecture (`Win32` maps to `x86`). If a branch changes architecture, an inherited RID is adapted; an RID explicitly defined on the item is preserved. Conflicting explicit metadata is reported before invocation. In cross-build, an `x86` branch without an explicit RID does not create macOS or Linux variants; an explicit RID selects the corresponding variant.

### Specifying `RuntimePlatform`

`RuntimePlatform` tells Zou an architecture, such as `x86`, `x64` or `arm64`, without selecting an OS on its own. Unlike it, `RuntimeIdentifier=win-arm64` specifies both Windows and ARM64. Both properties can influence RID construction and redistribution folders. For Go, runtime architecture also selects `GOARCH` (`386`, `amd64` or `arm64`) when `GoArch` is not already defined.

With `zou build`, `--runtime-platform` passes this property, notably when project configuration must remain `AnyCPU`:

```powershell
zou build agent.msbuildproj -x AnyCPU --runtime-platform arm64 --cross
```

This is equivalent to `-p:RuntimePlatform=arm64`; do not provide both for the same command. For an agent without an existing RID and with cross-build effectively enabled, this keeps `Platform=AnyCPU`, uses `arm64` and selects Windows, macOS and Linux. The scripts prepare `win-arm64`, `osx-arm64` and `linux-arm64` runtime items and corresponding folders. With `RuntimePlatform=x86`, only the Windows branch is selected by these rules. The project and tools must nevertheless support the requested platforms.

A RID can also supply the architecture when `Platform=AnyCPU` and `RuntimePlatform` is empty:

```powershell
zou build agent.msbuildproj -x AnyCPU -r win-arm64 --cross
```

`-r` or `--runtime` passes `RuntimeIdentifier`; it cannot be combined with `-p:RuntimeIdentifier`. Here the RID specifies Windows and ARM64, but `--cross` also enables other supported OSes: the build is not limited to Windows. Without cross-build, selection uses the RID or the host OS if the RID is empty.

A concrete platform such as `x64` or `Win32` determines `RuntimePlatform` itself, replacing a different supplied value. With `AnyCPU`, a supplied value is retained and must agree with a recognized RID architecture. If `Platform` is empty and the RID has a recognized suffix, the scripts also derive `Platform` and `RuntimePlatform` from the RID. Finally, for an ordinary project without an explicit RID, `RuntimePlatform` can construct a host-based RID; it is not solely a redistribution setting. `RuntimeIdentifier` is cleared for a `TargetFramework` beginning with `netstandard`.

## Platform determination

[`Boot.Runtime.props`](../Boot.Runtime.props) imports [`Boot.Platform.props`](../Boot.Platform.props), then [`Boot.CrossBuild.props`](../Boot.CrossBuild.props). Inputs below are values at import time.

| Input `Platform` | Result in `Boot.Platform.props` |
| --- | --- |
| `x86`, `x64`, `arm64` | `RuntimePlatform` receives `Platform`. |
| `Win32` | `Platform` remains `Win32`; `RuntimePlatform` becomes `x86`. |
| `AnyCPU` or `Any CPU` and RID ending in `-x86`, `-x64` or `-arm64` | `Platform` remains unchanged; if `RuntimePlatform` is empty it receives the RID architecture, case-insensitively. |
| `AnyCPU` or `Any CPU` and empty RID or no recognized suffix | `Platform` and `RuntimePlatform` retain existing values. |
| Empty and RID ending in `-x86`, `-x64` or `-arm64` | Both properties receive the architecture, case-insensitively. |
| Empty and RID empty or without a recognized suffix | This branch defines neither platform nor architecture. |
| Other nonempty value | Initial target `BootPlatformCheck` reports an error instead of replacing it with `x64`. |

The `Platforms` list defined by `Boot.Platform.props` is `AnyCPU;x86;x64;arm64`. Agents also declare `Debug` and `Release` configurations for `Win32`, `Any CPU` and `AnyCPU` in [`Agent.prolog.props`](../Agent.prolog.props). This does not guarantee that all solution projects support each platform.

`BootPlatformCheck` validates consistency between `Platform`, `RuntimePlatform`, the input RID and TFM. For `Win32`, `x86`, `x64` and `arm64`, it checks a recognized RID suffix; `Platform=x64` with `RuntimeIdentifier=win-arm64` is an error. With `AnyCPU` or `Any CPU`, an existing `RuntimePlatform` is preserved but must agree with a recognized RID architecture. A TFM containing `-windows` is incompatible with an explicit RID not starting with `win`, e.g. `net8.0-windows` and `linux-x64` produce `ZOU1010`. RIDs without recognized architecture suffixes, such as `browser-wasm`, are not rejected by architecture checks. The check uses the RID present during import, even if `Boot.Runtime.props` later clears it for `netstandard`.

`Platform` and `RuntimePlatform` are declared with `TreatAsLocalProperty` in `Boot.Platform.props`, so local assignments can modify values received as command-line global properties.

## RID construction

### Ordinary project

For a project without `ZouAgentType`, if `RuntimeIdentifier` is empty and `RuntimePlatform` nonempty, `Boot.Runtime.props` constructs a RID using the host OS:

| `RuntimePlatform` | Windows | macOS | Linux or WSL |
| --- | --- | --- | --- |
| `x64` | `win-x64` | `osx-x64` | `linux-x64` |
| `arm64` | `win-arm64` | `osx-arm64` | `linux-arm64` |

These examples assume default prefixes; `WinRuntimePrefix`, `OsxRuntimePrefix` and `LinuxRuntimePrefix` can change them. An existing RID is preserved. For a `TargetFramework` beginning with `netstandard`, the file clears `RuntimeIdentifier`; this property is also treated locally.

For example, `Platform=arm64` can lead to `RuntimeIdentifier=win-arm64` for an ordinary project evaluated on Windows. This does not make `Platform` and `RuntimeIdentifier` interchangeable: other projects or imports can apply different rules.

For these projects, `RuntimeOs` identifies the host OS and `RuntimeFolder` is that OS optionally followed by `-$(RuntimePlatform)`. These folder properties are not derived from the OS of a different explicit RID.

### RID list

If `RuntimeIdentifiers` is empty, `Boot.Runtime.props` initializes it to `win-x86;win-x64;win-arm64;osx-x64;osx-arm64;linux-x64;linux-arm64`. This does not apply when the RID begins with `browser` or `PackAsTool=true`. An existing list is preserved.

### Zou agents

For an agent (`ZouAgentType` nonempty), `Boot.Runtime.props` creates `@(RuntimeOs)` items according to `BuildWin`, `BuildOsx` and `BuildLinux`. Each receives `RuntimeFolder` and, where conditions permit, `RuntimeIdentifier` metadata. An existing RID whose prefix matches the OS is preserved; otherwise a RID is constructed with the OS prefix and `RuntimePlatform`.

These items feed imports and copies, which can be expanded per OS: see [`ImportProject.targets`](../ImportProject.targets) and [`CopyFile.targets`](../CopyFile.targets). Each item's RID is retained for publishing, including with a WindowsDesktop framework, to target the requested architecture rather than the host's. It is not always passed to imported projects: `ImportProject.targets` clears it in particular when `Build` is explicitly requested. The parent's `ZouAgentType` is not passed as default metadata: each child agent determines its own type.

## Cross-build

`Boot.CrossBuild.props` calculates `BuildWin`, `BuildOsx`, `BuildLinux` and `BuildAny` from `CrossBuild`, the RID, host OS and `RuntimePlatform`.

- `CrossBuild` defaults to `false` and is forced to `false` in Visual Studio and for projects without `ZouAgentType`.
- `SkipCrossBuild=true` temporarily disables cross-build while flags are calculated, then restores the previous `CrossBuild` value.
- For an effective cross-build, if `Platform`, `RuntimePlatform` and `RuntimeIdentifier` are empty after importing `Boot.Platform.props`, `Boot.CrossBuild.props` sets `Platform` and `RuntimePlatform` to `x64`. An explicit architecture or one derived from a recognized RID is retained.
- Without cross-build, the OS is selected from the RID prefix or the host OS if the RID is empty.
- macOS and Linux are selected only when `RuntimePlatform` ends in `64`: this covers `x64` and `arm64`, not `x86` or an empty value.
- For an agent with `CrossBuild=true` and `RuntimePlatform=arm64`, all three OS flags can be enabled, producing corresponding Windows, macOS and Linux runtime items. With `x86`, these rules can enable only Windows.
- For an imported C# project, Zou queries the project with each variant's build properties when its RID is non-Windows. If all resolved TFMs target Windows, the variant is skipped and reported; variants with no RID or a Windows RID are unchanged. The suffix is determined by the child project, not `BareTargetFramework`. A direct request combining a Windows TFM with a non-Windows RID remains error `ZOU1010`. For a multi-targeted project mixing Windows and non-Windows TFMs, filtering neither separates TFMs nor removes the whole variant.
- If cross-build is effectively enabled for an agent and `RuntimePlatform` is empty, the initial target `BootCrossBuildCheck` reports an error rather than producing only Windows outputs. Specify `Platform=x86`, `x64`, `arm64` or `Win32`; if `Platform` is empty, `AnyCPU` or `Any CPU`, a recognized RID architecture can also determine it. This check does not apply when cross-build is disabled, including `SkipCrossBuild=true`.

Flags are calculated before `Boot.Runtime.props` potentially constructs a RID, so they reflect the RID present when `Boot.CrossBuild.props` is imported.

For an agent with effective cross-build and no pre-existing RID:

| `RuntimePlatform` | `BuildWin` | `BuildOsx` | `BuildLinux` | OS-item RIDs with default prefixes |
| --- | --- | --- | --- | --- |
| `x86` | `true` | `false` | `false` | `win-x86` |
| `x64` | `true` | `true` | `true` | `win-x64`, `osx-x64`, `linux-x64` |
| `arm64` | `true` | `true` | `true` | `win-arm64`, `osx-arm64`, `linux-arm64` |
| Empty | `true` | `false` | `false` | No RID; `ZOU1008` stops the build. |

## Redistribution and folders

[`Redist.props`](../Redist.props) determines `RedistByRuntime` from cross-build, selected OSes and `OutDir`. When redistribution by runtime is enabled, imports and copies can include `RuntimeFolder` in the destination, e.g. `win-arm64` or `linux-arm64`. `RedistByFramework` optionally adds the framework. See [`Redist.ImportProject.targets`](../Redist.ImportProject.targets), [`Redist.ImportFile.targets`](../Redist.ImportFile.targets) and [`Redist.CopyFile.targets`](../Redist.CopyFile.targets).

When supplied, `RedistX86Framework`, `RedistX64Framework` and `RedistArm64Framework` metadata select the framework according to each child's effective architecture.

## Using `zou build`

`zou build` does not itself set a default platform. A solution, project, SDK or other files may already have set one. For an agent without a platform, architecture or RID, the prologue chooses `ZouDefaultPlatform`, which defaults to `x64`, with or without `--cross`.

```powershell
zou build agent.msbuildproj
zou build projet.sln -x arm64
zou build projet.sln -c "Debug;Release" -x "x64;arm64"
zou build agent.msbuildproj --cross
zou build agent.msbuildproj -x arm64 --cross
```

`-x` passes `Platform` to MSBuild. A list produces one operation per configuration/platform combination. `-r` / `--runtime` passes `RuntimeIdentifier` and `--runtime-platform` passes `RuntimePlatform`; each accepts one value applied to every operation. `--cross` passes `CrossBuild=true`; its effective behavior depends on the agent and environment rules above. The command also passes `RedistByRuntime=true` when `--cross` is requested or multiple platforms are selected.

`dotnet build --arch` is different: it selects the architecture of the RID calculated by the .NET CLI, not directly the MSBuild solution platform. Check consistency before combining explicit platform and RID values.

## Diagnostics

Diagnostics are defined in [`zou.errors.props`](../zou.errors.props):

| Code | Symbol | Situation |
| --- | --- | --- |
| `ZOU1005` | `ErrorUnsupportedPlatform` | `Platform` contains an unrecognized value. |
| `ZOU1006` | `ErrorPlatformRidMismatch` | Concrete platform disagrees with the recognized input RID architecture. |
| `ZOU1007` | `ErrorPlatformRuntimeMismatch` | Concrete platform disagrees with `RuntimePlatform`. |
| `ZOU1008` | `ErrorCrossBuildNeedsPlatform` | Agent cross-build is enabled without a determined architecture. |
| `ZOU1009` | `ErrorRuntimePlatformRidMismatch` | With `AnyCPU` or `Any CPU`, `RuntimePlatform` disagrees with the recognized input RID architecture. |
| `ZOU1010` | `ErrorWindowsTfmRidMismatch` | TFM contains `-windows`, but the explicit RID does not start with `win`. |

- `zou build <project> -x arm64 -#` shows planned arguments without running the build.
- `zou build <agent> -x arm64 --trace redist` enables redistribution traces. For agents, `TraceAgentProlog` displays `DebugBootPlatform`, `Platform`, `RuntimePlatform`, RIDs and OS flags.
- `dotnet msbuild <project> -getProperty:Platform,RuntimePlatform,RuntimeIdentifier,RuntimeIdentifiers` inspects evaluated properties with the installed SDK. Evaluation alone does not replace observing a full build, especially for multi-target projects and item metadata produced by targets.
- `python -m unittest discover -s tests -p test_platform_runtime.py -v`, from the Zou root, runs MSBuild import integration tests with the installed .NET SDK.
- `python -m unittest discover -s tests -p test_agent_platform_graph.py -v` tests synthetic agent graphs without building business projects. If the `zou` CLI is installed, the test includes `zou build` without options.

For C++, [`private/Cpp.VariousSettings.Default.props`](../private/Cpp.VariousSettings.Default.props) defines `MachineARM64` for `arm64`. The project, dependencies and toolchain must nevertheless support the selected platform.
