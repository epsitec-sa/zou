# Agent redistribution context

[Français](forwarding-layout-fr.md)

An agent that delegates to other agents can import `Generic.Forward.props`, then `Import.targets`; a package project imports `Pack.targets`. `Generic.Agent.props` provides the same context without disabling local cross-build. The old names `Forward.props` and `Agent.props` remain compatibility aliases. An agent that directly builds a leaf continues to use the agent suited to that leaf.

To apply redistribution rules locally to projects or files, use `Redist.Import.targets`, or `Redist.Pack.targets` to create a package too. They import `Import.targets` or `Pack.targets`, respectively, then `Redist.targets`. The old `Cpp`, `Cs`, `Go` and `Goblin` import and pack scripts remain compatible aliases. Redist rules also select leaf targets; they are not limited to paths.

The context is selected early and passed to children through `ImportProject`:

- a directly invoked `.msbuildproj` agent defaults to redistribution layout;
- a `.vcxproj` agent, particularly when built by a solution, defaults to local layout;
- a child inherits its parent's context, even when its extension would otherwise imply a different default.

Thus a solution entry can invoke `.msbuildproj` agents without distributing their output; a redistribution `.msbuildproj` agent can invoke the same children with redistribution. Forwarding agents pass the output root and logical folder; transformations in `Redist.ImportProject.targets` apply to leaves, not child `.msbuildproj` agents. File imports and copies also apply redist layout only in that mode.

.NET leaves default to `Publish`; solutions and C++ and Go projects use `Build`. The effective target determines the directories and publish options. Child `.msbuildproj` projects continue to be invoked with `Build`, unless the item explicitly specifies a target. For a pack, .NET leaves are therefore published before being copied into the package.

In the Build log, a child `.msbuildproj` prefix shows its platform context, which does not imply the platforms built by its descendants. With `ZouShowAgentType=true`, it also shows the actual child agent type, for example `[Release|win-x64|CSharp.Forward]`:

```text
zou build projet.msbuildproj -p:ZouShowAgentType=true
```

This mode adds an MSBuild query of each child agent with its properties before building it; its `InitialTargets` may therefore also run during the query. The Clean log shows the type after `agent` in this mode.

## Exceptions

The following optional properties propagate to children:

- `ZouRedist=true` or `false` explicitly selects the layout;
- `ZouLeafTarget=Build` or `Publish` selects the default target for leaves in the branch.

They can be passed to MSBuild with `-p:` or specified as `ImportProject` metadata. Explicit branch metadata overrides values inherited from the parent, including command-line options. For a particular leaf, explicit `Targets` metadata takes precedence over `ZouLeafTarget`. An explicitly requested target must exist on the project; no automatic substitution is made.

```xml
<ImportProject Include="child.msbuildproj">
  <ZouRedist>false</ZouRedist>
  <ZouLeafTarget>Build</ZouLeafTarget>
</ImportProject>
```

An invalid value is reported. `RedistByRuntime` and `RedistByFramework` do not select the mode: in redistribution they control the components added to the path. A generic agent's `OutDir` root defaults to `$(WorkDir)bin\$(Configuration)\$(Platform)\` if no import or parent provides one.
