# Zou agents and redistribution

[Français](agents-and-redistribution-fr.md)

This guide explains how to compose a Zou project tree and choose the scripts at the beginning and end of an agent. The examples assume that `zou` is a sibling of the example project directory; adjust relative paths to match your bundle.

## Project model

| Element | Responsibility |
| --- | --- |
| Root agent | A `.msbuildproj` invoked directly, for example with `zou build path\root.msbuildproj`. |
| Intermediate agent | A nested `.msbuildproj` that selects and invokes other agents or leaves. |
| Leaf | A project or solution actually built by an agent, such as a `.csproj`, `.vcxproj`, `.goproj` or `.sln`. |
| `ImportProject` | An item identifying a child and optionally specifying properties for that child's invocation. `ImportProject.targets` prepares and invokes the children. |
| Redistribution | The rules that choose leaf targets and, when enabled, arrange outputs under the requested redistribution folders. |

An agent normally imports one `.props` file near the beginning, declares its children or imports a shared project-specific `.targets` file, then imports one ending `.targets` file. An agent's type describes its own context, not necessarily every language or platform in its descendants.

## Choosing the opening script

| Script | Use when | Context and cross-build |
| --- | --- | --- |
| `Generic.Forward.props` | The agent primarily delegates to other agents and needs no language-specific context. | Generic directories and settings; disables local cross-build expansion. |
| `Generic.Agent.props` | The agent needs a generic context but must retain the possibility of local cross-build expansion. | Generic directories and settings; does not itself force `SkipCrossBuild`. |
| `Cpp.Forward.props` | A delegating agent needs C++ context, for example C++ directory or toolset settings. | Imports `Cpp.Agent.props` and disables local cross-build expansion. |
| `Cs.Forward.props` | A delegating agent needs C# context, including its framework and directory settings. | Imports `Cs.Agent.props` and disables local cross-build expansion. |
| `Go.Forward.props` | A delegating agent specifically needs Go context. | Imports `Go.Agent.props` and disables local cross-build expansion. |
| `Goblin.Forward.props` | A delegating agent specifically needs Goblin context. | Imports `Goblin.Agent.props` and disables local cross-build expansion; Goblin prerequisites still apply. |
| `Cpp.Agent.props` | The agent needs C++ settings, typically for native leaves or solutions. | C++ toolset and directory settings; does not itself force `SkipCrossBuild`. |
| `Cs.Agent.props` | The agent needs C# settings, typically for .NET leaves. | C# framework and directory settings; does not itself force `SkipCrossBuild`. |
| `Go.Agent.props` | The agent needs Go settings, typically for Go leaves. | Go tool and directory settings; does not itself force `SkipCrossBuild`. |
| `Goblin.Agent.props` | The agent needs Goblin-specific settings and prerequisites. | Goblin paths and checks; does not itself force `SkipCrossBuild`. |

`Forward` is a role, not a separate language: each forward script sets `SkipCrossBuild=true` and imports the corresponding agent script. This avoids multiplying work at that level; it does not mean descendants cannot select or build multiple platforms. A non-forward agent merely permits local expansion when the other cross-build conditions are satisfied; it does not enable cross-build by itself.

`Agent.props` and `Forward.props` are compatibility aliases for `Generic.Agent.props` and `Generic.Forward.props`; use the explicit generic names in new projects.

## Choosing the ending script

| Script | Use when | Effect |
| --- | --- | --- |
| `Import.targets` | The agent delegates or imports without applying redistribution transformations itself. | Provides project/file import and related build actions. |
| `Pack.targets` | The agent also packages the outputs, without adding redistribution transformations at this level. | Imports `Import.targets` and provides packaging. |
| `Redist.Import.targets` | This agent needs redistribution rules for its own imported projects or files, without packaging. | Imports `Import.targets`, then `Redist.targets`. |
| `Redist.Pack.targets` | This agent needs both redistribution rules and packaging. | Imports `Pack.targets`, then `Redist.targets`. |

The opening and ending choices are independent: for example, `Cpp.Agent.props` can be paired with `Redist.Import.targets`, and `Generic.Forward.props` with `Pack.targets`. Choose the ending based on what happens **at that agent**, not just on the languages below it. A forwarding parent may use `Import.targets` while a child applies its own redist rules. `Redist.targets` affects leaf target selection as well as output paths; replacing a redist ending with plain `Import.targets` or `Pack.targets` is not equivalent.

The former `Cpp`, `Cs`, `Go` and `Goblin` variants of `*.Import.targets` and `*.Pack.targets` remain compatibility aliases for `Redist.Import.targets` and `Redist.Pack.targets`, respectively. Prefer the common names for new projects.

## Context, targets and platforms

| Setting | Meaning and precedence |
| --- | --- |
| `ZouRedist` | Selects redistributed (`true`) or local (`false`) layout. A directly invoked `.msbuildproj` defaults to redist; a `.vcxproj` defaults to local. A child inherits its parent's context unless its `ImportProject` item overrides it. |
| `RedistFolder` | Logical output folder for a leaf when redist layout is enabled. `RedistByRuntime` and `RedistByFramework` additionally control runtime and framework path components; they do not enable redist mode. |
| `ZouLeafTarget` | Optional branch default, `Build` or `Publish`, passed down to leaves. Explicit `Targets` metadata on a leaf takes precedence. |
| `Platform` | The current project's MSBuild configuration platform, such as `x86`, `x64`, `Win32` or `AnyCPU`. |
| `RuntimePlatform` | Runtime architecture used by Zou; `Win32` maps to `x86`. `AnyCPU` can be paired with a runtime architecture. |
| `RuntimeIdentifier` | Runtime OS and architecture, such as `win-x64` or `linux-arm64`. |
| `ZouDefaultPlatform` | Default chosen before the agent import when no platform, runtime architecture or RID is supplied. Otherwise the agent default is `x64`. |
| `ImportProject` platform metadata | Explicit child `Platform`, `RuntimePlatform` or `RuntimeIdentifier` specifies the child's context and takes precedence over inherited parent values, including command-line options. Incompatible explicit values are errors. |

Parent properties describe the parent and can select its children. Item metadata describes a particular child invocation; changing a property after the agent import does not automatically recompute previously evaluated runtime items. When a branch changes architecture, an inherited RID is adapted; an explicit child RID is preserved and checked for consistency.

With a redist ending, .NET project leaves default to `Publish`; C++ projects, Go projects and solutions default to `Build`. Nested `.msbuildproj` agents default to `Build`. Other extensions depend on the agent context; check that the resulting target exists. In particular, current `.goblinproj` leaves can be selected for `Publish` even when they only implement `Build`. Do not assume that choosing a Goblin agent makes that target available: an explicit target may be needed, and the leaf's own output layout must also be checked. `ZouLeafTarget` and explicit `Targets` override leaf defaults but never create missing targets.

## Examples

### Forward a tree to two platform-specific branches

```xml
<Project DefaultTargets="Build">
  <Import Project="..\zou\Generic.Forward.props" />

  <ItemGroup>
    <ImportProject Include="platform.build.msbuildproj">
      <Platform>x86</Platform>
    </ImportProject>
    <ImportProject Include="platform.build.msbuildproj">
      <Platform>x64</Platform>
    </ImportProject>
  </ItemGroup>

  <Import Project="$(ZouDir)Import.targets" />
</Project>
```

The parent forwards twice with explicit child platforms, even if the parent itself has one platform. Each child can use its own `$(RuntimePlatform)` to select projects. Its own agent and ending scripts determine its behavior.

### Publish a .NET leaf into a redistribution folder

```xml
<Project DefaultTargets="Build">
  <Import Project="..\zou\Cs.Agent.props" />

  <ItemGroup>
    <ImportProject Include="app\app.csproj">
      <RedistFolder>apps\sample</RedistFolder>
    </ImportProject>
  </ItemGroup>

  <Import Project="$(ZouDir)Redist.Import.targets" />
</Project>
```

A directly invoked `.msbuildproj` uses redist layout by default. The .NET leaf defaults to `Publish`, with `apps\sample` added to the output path; the root and optional framework/runtime components depend on the surrounding configuration. The same agent can inherit local mode from a parent, in which case redist path transformations are not applied.

### Package a delegated subtree

```xml
<Project DefaultTargets="Build">
  <Import Project="..\zou\Generic.Forward.props" />

  <ItemGroup>
    <ImportProject Include="component.build.msbuildproj" />
  </ItemGroup>

  <Import Project="$(ZouDir)Pack.targets" />
</Project>
```

The child applies any redistribution rules it needs. The parent then packages the resulting files. If the parent itself needs redist transformations for its own imported projects or files, use `Redist.Pack.targets` instead.

### Set a default and override one child

```xml
<Project DefaultTargets="Build">
  <PropertyGroup>
    <ZouDefaultPlatform>arm64</ZouDefaultPlatform>
  </PropertyGroup>
  <Import Project="..\zou\Generic.Forward.props" />

  <ItemGroup>
    <ImportProject Include="default.build.msbuildproj" />
    <ImportProject Include="legacy.build.msbuildproj">
      <Platform>x86</Platform>
      <ZouRedist>false</ZouRedist>
      <ZouLeafTarget>Build</ZouLeafTarget>
    </ImportProject>
  </ItemGroup>

  <Import Project="$(ZouDir)Import.targets" />
</Project>
```

The default applies only if the parent received no platform, runtime architecture or RID. The `legacy` item explicitly selects x86 and overrides the inherited layout and leaf target for that branch. A leaf's own explicit `Targets` still wins.

For diagnostics, `zou build path\root.msbuildproj -p:ZouShowAgentType=true` includes each child agent's type in the prefix. This queries each child before building it, so its `InitialTargets` may run during the query too. The displayed platform describes that agent's context, not necessarily every platform built below it.

For further detail, see [forwarding and layout](forwarding-layout-en.md) and [platform and runtime interaction](platform-runtime-interaction-en.md).
