# Contexte de redistribution des agents

[English](forwarding-layout-en.md)

Un agent qui délègue à d'autres agents peut importer `Generic.Forward.props` puis `Import.targets` ; un projet de package importe `Pack.targets`. `Generic.Agent.props` fournit le même contexte sans désactiver le cross-build local. Les anciens noms `Forward.props` et `Agent.props` restent des alias de compatibilité. L'agent qui construit directement une feuille continue d'utiliser l'agent adapté à cette feuille.

Pour appliquer localement les règles de redistribution aux projets ou aux fichiers, utiliser `Redist.Import.targets`, ou `Redist.Pack.targets` pour créer également un package. Ils importent respectivement `Import.targets` ou `Pack.targets`, puis `Redist.targets`. Les anciens scripts `Cpp`, `Cs`, `Go` et `Goblin` d'import et de pack restent des alias compatibles. Les règles redist sélectionnent aussi les cibles des feuilles ; elles ne se limitent pas aux chemins.

Le contexte est choisi tôt et transmis aux enfants par `ImportProject` :

- un agent `.msbuildproj` lancé directement utilise par défaut le layout de redistribution ;
- un agent `.vcxproj`, notamment lorsqu'il est construit par une solution, utilise par défaut le layout local ;
- un enfant hérite du contexte de son parent, même si son extension aurait conduit à un autre défaut.

Ainsi, une entrée de solution peut invoquer des agents `.msbuildproj` sans répartir leurs sorties ; un agent `.msbuildproj` de redistribution peut invoquer les mêmes enfants avec répartition. Les agents de forwarding transmettent la racine de sortie et le dossier logique ; les transformations de `Redist.ImportProject.targets` s'appliquent aux feuilles, pas aux enfants `.msbuildproj`. Les imports et copies de fichiers appliquent également le layout redist seulement dans ce mode.

Les feuilles .NET utilisent par défaut `Publish` ; les solutions, projets C++ et Go utilisent `Build`. La cible effective détermine les répertoires et les options de publication. Les projets enfants `.msbuildproj` restent invoqués par leur cible `Build`, sauf cible explicitement indiquée sur l'item. Pour un pack, les feuilles .NET sont donc publiées avant la copie dans le package.

Dans le journal Build, le préfixe d'un enfant `.msbuildproj` indique son contexte de plateforme, qui ne présume pas des plateformes construites par ses descendants. En activant `ZouShowAgentType=true`, il indique également le type réel de l'agent, par exemple `[Release|win-x64|CSharp.Forward]` :

```text
zou build projet.msbuildproj -p:ZouShowAgentType=true
```

Le mode ajoute une interrogation MSBuild de chaque agent enfant avec ses propriétés, avant sa construction ; ses `InitialTargets` peuvent donc aussi s'exécuter lors de cette interrogation. Le journal Clean affiche le type après `agent` dans ce mode.

## Exceptions

Les propriétés suivantes sont facultatives et se propagent aux enfants :

- `ZouRedist=true` ou `false` choisit explicitement le layout ;
- `ZouLeafTarget=Build` ou `Publish` choisit la cible par défaut des feuilles de la branche.

Elles peuvent être fournies à MSBuild avec `-p:` ou définies comme métadonnées sur un `ImportProject`. Les métadonnées explicites d'une branche priment sur les valeurs héritées du parent, y compris les options de commande. Pour une feuille particulière, une métadonnée `Targets` explicite prime sur `ZouLeafTarget`. Une cible explicitement demandée doit exister sur le projet ; aucune substitution automatique n'est effectuée.

```xml
<ImportProject Include="child.msbuildproj">
  <ZouRedist>false</ZouRedist>
  <ZouLeafTarget>Build</ZouLeafTarget>
</ImportProject>
```

Une valeur invalide est signalée. `RedistByRuntime` et `RedistByFramework` ne choisissent pas le mode : en redistribution, elles contrôlent les composants ajoutés au chemin. La racine `OutDir` d'un agent générique est par défaut `$(WorkDir)bin\$(Configuration)\$(Platform)\` si aucun import ou parent n'en fournit une.
