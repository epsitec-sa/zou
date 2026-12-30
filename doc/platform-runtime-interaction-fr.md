# Plateforme, architecture et Runtime Identifier dans zou

[English](platform-runtime-interaction-en.md)

Ce document décrit les interactions entre les propriétés MSBuild et les agents zou. Les valeurs obtenues dépendent du projet, de l'ordre des imports, du framework et des propriétés déjà définies lors de l'évaluation. Les exemples ci-dessous supposent que le projet importe les fichiers zou mentionnés.

## Vue d'ensemble

| Étape | Fichier principal | Rôle |
| --- | --- | --- |
| Plateforme et architecture | [`Boot.Platform.props`](../Boot.Platform.props) | Détermine `Platform` et `RuntimePlatform` et vérifie leur cohérence avec le RID d'entrée. |
| Sélection des OS | [`Boot.CrossBuild.props`](../Boot.CrossBuild.props) | Calcule `BuildWin`, `BuildOsx` et `BuildLinux`, notamment en fonction de `CrossBuild` et de l'architecture. |
| RID et dossiers | [`Boot.Runtime.props`](../Boot.Runtime.props) | Construit, selon le type de projet, un RID hôte ou des éléments de runtime par OS. |
| Redistribution | [`Redist.props`](../Redist.props) et `Redist.*.targets` | Déterminent l'organisation des sorties et les frameworks utilisés pour la redistribution. |

### Exemples de combinaisons

Les exemples supposent qu'aucune autre propriété ne modifie les résultats décrits.

| Entrées | Résultat |
| --- | --- |
| `Platform=Win32` | `RuntimePlatform=x86`. |
| `Platform=arm64` | `RuntimePlatform=arm64` ; un projet ordinaire sans RID explicite obtient le RID de l'hôte, par exemple `win-arm64` sous Windows. |
| `Platform` vide, `RuntimeIdentifier=linux-x64` | `Platform=x64` et `RuntimePlatform=x64` ; le RID fourni est conservé, sauf notamment pour `netstandard`. |
| `Platform=AnyCPU`, `RuntimeIdentifier=win-arm64` | `Platform` reste `AnyCPU` et `RuntimePlatform` devient `arm64`. |
| `Platform=AnyCPU`, `RuntimePlatform=x64`, `RuntimeIdentifier=win-arm64` | Erreur `ZOU1009` : architectures incompatibles. |
| `Platform=x64`, `RuntimeIdentifier=win-arm64` | Erreur `ZOU1006` : architectures incompatibles. |
| `TargetFramework=net8.0-windows`, `RuntimeIdentifier=linux-x64` | Erreur `ZOU1010` : un TFM Windows ne peut pas être publié avec un RID non-Windows. |
| Agent, `CrossBuild=true`, sans plateforme, architecture ni RID | `Platform=x64` et `RuntimePlatform=x64` ; Windows, macOS et Linux sont sélectionnés. |
| Agent, `CrossBuild=true`, `Platform=arm64` | Les OS Windows, macOS et Linux sont sélectionnés. |
| Agent, `CrossBuild=true`, `Platform=x86` | Windows est sélectionné ; macOS et Linux ne le sont pas. |
| Agent, `CrossBuild=true`, `Platform=AnyCPU`, `RuntimeIdentifier=linux-x64` | `RuntimePlatform=x64` ; Windows, macOS et Linux sont sélectionnés. |
| Agent, `CrossBuild=true`, `Platform=AnyCPU`, sans `RuntimePlatform` ni RID d'architecture reconnue | Erreur `ZOU1008`. |

## Les notions

| Nom | Rôle |
| --- | --- |
| `Platform` | Plateforme de la configuration MSBuild du projet ou de la solution, par exemple `x64`, `arm64`, `Win32` ou `AnyCPU`. |
| `PlatformTarget` | Cible de compilation .NET ; ce n'est pas la même propriété que `Platform`. |
| `RuntimePlatform` | Architecture utilisée par les scripts zou pour calculer les runtimes et organiser la redistribution. |
| `RuntimeIdentifier` (RID) | Identifiant du runtime ciblé, par exemple `win-arm64` ou `linux-x64`. |
| `RuntimeIdentifiers` | Liste de RID déclarés pour le projet ; ce n'est pas en soi une demande de build pour chacun d'eux. |
| `RuntimeOs` et `RuntimeFolder` | Propriétés ou métadonnées utilisées par zou pour les OS et les dossiers de redistribution. |

Le flux principal est le suivant :

```text
Platform ────────────────┐
                         ├─> RuntimePlatform ─> RID et dossiers
RuntimeIdentifier ───────┘                      selon le type de projet
```

Lorsque `Platform` est vide, un RID reconnu peut déterminer `Platform` et `RuntimePlatform`. Avec `AnyCPU` ou `Any CPU`, il peut déterminer `RuntimePlatform` sans modifier `Platform`. Une plateforme concrète reste prioritaire et doit être cohérente avec l'architecture du RID.

### Valeur par défaut des agents

Avant les imports C++ et le calcul des runtimes, `Agent.prolog.props` choisit `Platform=x64` si `Platform`, `RuntimePlatform` et `RuntimeIdentifier` sont tous vides. Cela concerne aussi les agents forward. Le projet peut choisir un autre défaut en définissant `ZouDefaultPlatform` **avant** l'import de l'agent :

```xml
<PropertyGroup>
  <ZouDefaultPlatform>arm64</ZouDefaultPlatform>
</PropertyGroup>
<Import Project="..\zou\Generic.Forward.props" />
```

Une plateforme, une architecture runtime ou un RID déjà fourni empêche l'application de ce défaut. Un changement de plateforme après l'import de l'agent ne recalcule pas automatiquement les éléments de runtime déjà évalués.

### Projet courant et projets enfants

Les propriétés `$(Platform)` et `$(RuntimePlatform)` décrivent le projet courant ; elles peuvent notamment servir aux conditions qui sélectionnent ses enfants. Les métadonnées `%(ImportProject.Platform)`, `%(ImportProject.RuntimePlatform)` et `%(ImportProject.RuntimeIdentifier)` définissent le contexte d'une invocation enfant et priment sur les valeurs héritées du parent, y compris les options de commande.

```xml
<ImportProject Include="child.msbuildproj">
  <Platform>x86</Platform>
  <!-- Opt-in : utiliser la plateforme demandée au parent. -->
  <Platform Condition="'$(UseRequestedPlatform)' == 'true'">$(Platform)</Platform>
</ImportProject>
```

En l'absence de métadonnée explicite, l'enfant hérite du contexte du parent. Une plateforme concrète détermine son architecture (`Win32` correspond à `x86`). Si une branche change d'architecture, un RID hérité est adapté à cette architecture ; un RID explicitement défini sur l'item est conservé. Les métadonnées explicites contradictoires sont signalées avant l'invocation. En cross-build, une branche `x86` sans RID explicite ne crée pas de variantes macOS ou Linux ; un RID explicite sélectionne la variante correspondante.

### Préciser `RuntimePlatform`

`RuntimePlatform` indique aux scripts zou une architecture, par exemple `x86`, `x64` ou `arm64`, sans sélectionner à elle seule un OS. Elle se distingue du RID : `RuntimeIdentifier=win-arm64` indique à la fois Windows et ARM64. Les deux propriétés peuvent influencer la construction des RID et les dossiers de redistribution. Pour Go, l'architecture runtime sert aussi à choisir `GOARCH` (`386`, `amd64` ou `arm64`) si `GoArch` n'est pas déjà défini.

Avec `zou build`, l'option `--runtime-platform` transmet cette propriété, notamment lorsque la configuration du projet doit rester `AnyCPU` :

```powershell
zou build agent.msbuildproj -x AnyCPU --runtime-platform arm64 --cross
```

Elle est équivalente à `-p:RuntimePlatform=arm64` ; il ne faut pas fournir les deux pour une même commande.

Pour un agent zou, si aucun RID n'est déjà défini et que le cross-build est effectivement activé, cette commande conserve `Platform=AnyCPU`, utilise l'architecture `arm64` et sélectionne Windows, macOS et Linux. Les scripts préparent les éléments de runtime `win-arm64`, `osx-arm64` et `linux-arm64` ainsi que les dossiers correspondants. Avec `RuntimePlatform=x86`, seule la branche Windows est sélectionnée par ces règles. Le projet et les outils doivent néanmoins prendre en charge les plateformes demandées.

Un RID peut aussi fournir l'architecture lorsque `Platform=AnyCPU` et `RuntimePlatform` est vide :

```powershell
zou build agent.msbuildproj -x AnyCPU -r win-arm64 --cross
```

`-r` ou `--runtime` transmet `RuntimeIdentifier` ; il ne peut pas être combiné avec `-p:RuntimeIdentifier`.

Ici, le RID indique Windows et ARM64, mais `--cross` active également les autres OS pris en charge : le build ne se limite pas à Windows. Sans cross-build, les règles de sélection utilisent le RID ou, s'il est vide, l'OS hôte.

Une plateforme concrète comme `x64` ou `Win32` détermine elle-même `RuntimePlatform` : elle remplace une valeur différente fournie pour cette propriété. Avec `AnyCPU`, au contraire, une valeur fournie est conservée et doit être cohérente avec l'architecture du RID lorsqu'elle est reconnue. Si `Platform` est vide et que le RID a un suffixe reconnu, les scripts déduisent aussi `Platform` et `RuntimePlatform` du RID.

Enfin, pour un projet ordinaire sans RID explicite, `RuntimePlatform` peut servir à construire un RID basé sur l'OS hôte ; elle ne concerne donc pas uniquement la redistribution. Pour un `TargetFramework` commençant par `netstandard`, le RID est vidé.

## Détermination de la plateforme

[`Boot.Runtime.props`](../Boot.Runtime.props) importe d'abord [`Boot.Platform.props`](../Boot.Platform.props), puis [`Boot.CrossBuild.props`](../Boot.CrossBuild.props). Les valeurs dans la colonne d'entrée sont celles présentes **au moment de cet import**.

| `Platform` à l'entrée | Résultat dans `Boot.Platform.props` |
| --- | --- |
| `x86`, `x64`, `arm64` | `RuntimePlatform` reçoit la valeur de `Platform`. |
| `Win32` | `Platform` reste `Win32` ; `RuntimePlatform` devient `x86`. |
| `AnyCPU` ou `Any CPU` et RID finissant par `-x86`, `-x64` ou `-arm64` | `Platform` reste inchangé ; si `RuntimePlatform` est vide, il prend l'architecture du RID, indépendamment de la casse du suffixe. |
| `AnyCPU` ou `Any CPU` et RID vide ou sans suffixe reconnu | `Platform` et `RuntimePlatform` conservent leurs valeurs existantes. |
| Vide et RID finissant par `-x86`, `-x64` ou `-arm64` | `Platform` et `RuntimePlatform` prennent cette architecture, indépendamment de la casse du suffixe. |
| Vide et RID sans suffixe reconnu, ou RID vide | Aucune plateforme ni architecture n'est définie par cette branche. |
| Autre valeur non vide | La cible initiale `BootPlatformCheck` signale une erreur ; elle ne remplace pas la plateforme par `x64`. |

La liste `Platforms` définie par `Boot.Platform.props` est `AnyCPU;x86;x64;arm64`. Les agents déclarent aussi les configurations `Debug` et `Release` pour `Win32`, `Any CPU` et `AnyCPU` dans [`Agent.prolog.props`](../Agent.prolog.props). La liste ne garantit pas que tous les projets d'une solution prennent en charge chaque plateforme.

`BootPlatformCheck` contrôle la cohérence entre `Platform`, `RuntimePlatform`, le RID d'entrée et le TFM. Pour les plateformes `Win32`, `x86`, `x64` et `arm64`, il vérifie le suffixe du RID lorsqu'il est reconnu ; par exemple, `Platform=x64` et `RuntimeIdentifier=win-arm64` produisent une erreur. Avec `AnyCPU` ou `Any CPU`, un `RuntimePlatform` déjà fourni est conservé, mais doit correspondre à l'architecture reconnue du RID. Un TFM contenant `-windows` est également incompatible avec tout RID explicite qui ne commence pas par `win` ; par exemple, `net8.0-windows` et `linux-x64` produisent `ZOU1010`. Les RID sans suffixe d'architecture reconnu, tels que `browser-wasm`, ne sont pas rejetés par les contrôles d'architecture. Le contrôle utilise le RID présent lors de l'import, même si `Boot.Runtime.props` le vide ensuite pour `netstandard`.

Les propriétés `Platform` et `RuntimePlatform` sont déclarées avec `TreatAsLocalProperty` dans `Boot.Platform.props` : les affectations locales du fichier peuvent donc modifier les valeurs reçues comme propriétés globales de ligne de commande.

## Construction du RID

### Projet ordinaire

Pour un projet sans `ZouAgentType`, si `RuntimeIdentifier` est vide et `RuntimePlatform` non vide, `Boot.Runtime.props` construit un RID avec l'OS sur lequel MSBuild s'exécute :

| `RuntimePlatform` | Windows | macOS | Linux ou WSL |
| --- | --- | --- | --- |
| `x64` | `win-x64` | `osx-x64` | `linux-x64` |
| `arm64` | `win-arm64` | `osx-arm64` | `linux-arm64` |

Ces exemples supposent les préfixes par défaut. `WinRuntimePrefix`, `OsxRuntimePrefix` et `LinuxRuntimePrefix` permettent de les modifier. La règle préserve un RID déjà renseigné. Pour un `TargetFramework` commençant par `netstandard`, le fichier vide `RuntimeIdentifier` ; cette propriété est elle aussi traitée localement.

Par exemple, `Platform=arm64` peut conduire à `RuntimeIdentifier=win-arm64` pour un projet ordinaire évalué sur Windows. Cela ne rend pas les options `Platform` et `RuntimeIdentifier` interchangeables : d'autres projets ou imports peuvent appliquer d'autres règles.

Pour ces projets, la propriété `RuntimeOs` désigne l'OS hôte et `RuntimeFolder` vaut cet OS, éventuellement suivi de `-$(RuntimePlatform)`. Ces propriétés de dossier ne sont pas calculées à partir de l'OS d'un RID explicite différent de l'hôte.

### Liste des RID

Si `RuntimeIdentifiers` est vide, `Boot.Runtime.props` le renseigne avec `win-x86;win-x64;win-arm64;osx-x64;osx-arm64;linux-x64;linux-arm64`. Cette initialisation ne s'applique pas lorsque le RID commence par `browser` ou lorsque `PackAsTool=true`. Une liste déjà fournie est conservée.

### Agents zou

Pour un agent (`ZouAgentType` non vide), `Boot.Runtime.props` crée des éléments `@(RuntimeOs)` selon les indicateurs `BuildWin`, `BuildOsx` et `BuildLinux`. Chaque élément reçoit une métadonnée `RuntimeFolder` et, lorsque les conditions le permettent, `RuntimeIdentifier`. Un RID existant dont le préfixe correspond à l'OS est conservé ; sinon, un RID est construit avec le préfixe de cet OS et `RuntimePlatform`.

Ces éléments alimentent notamment les opérations d'import et de copie, qui peuvent être déclinées par OS : voir [`ImportProject.targets`](../ImportProject.targets) et [`CopyFile.targets`](../CopyFile.targets). Le RID de chaque élément est conservé pour la publication, y compris avec un framework WindowsDesktop, afin de cibler l'architecture demandée plutôt que celle de l'hôte. Il n'est pas toujours transmis aux projets importés : `ImportProject.targets` l'efface notamment lorsque la cible `Build` est explicitement indiquée. Le type d'agent `ZouAgentType` du parent n'est pas transmis comme métadonnée par défaut : chaque agent enfant détermine son propre type.

## Cross-build

`Boot.CrossBuild.props` calcule `BuildWin`, `BuildOsx`, `BuildLinux` et `BuildAny` à partir de `CrossBuild`, du RID, de l'OS hôte et de `RuntimePlatform`.

- `CrossBuild` vaut `false` par défaut. Il est forcé à `false` dans Visual Studio et pour les projets sans `ZouAgentType`.
- `SkipCrossBuild=true` désactive temporairement le cross-build pendant le calcul des indicateurs, puis la valeur précédente de `CrossBuild` est restaurée.
- Pour un cross-build effectif, si `Platform`, `RuntimePlatform` et `RuntimeIdentifier` sont vides après l'import de `Boot.Platform.props`, `Boot.CrossBuild.props` définit `Platform` et `RuntimePlatform` à `x64`. Une architecture explicite ou déduite d'un RID reconnu est conservée.
- En l'absence de cross-build, l'OS est sélectionné à partir du préfixe du RID ou, si celui-ci est vide, à partir de l'OS hôte.
- macOS et Linux ne sont sélectionnés que si `RuntimePlatform` se termine par `64`. Cette condition couvre `x64` et `arm64`, mais pas `x86` ni une valeur vide.
- Pour un agent avec `CrossBuild=true` et `RuntimePlatform=arm64`, les indicateurs des trois OS peuvent être activés, conduisant aux éléments de runtime Windows, macOS et Linux correspondants. Avec `x86`, seule la branche Windows peut être activée par ces règles.
- Pour un projet C# importé, zou interroge le projet avec les propriétés de build de chaque variante ayant un RID non Windows. Si tous les TFM résolus ciblent Windows, cette variante est ignorée et signalée ; les variantes sans RID ou avec un RID Windows restent inchangées. Le suffixe est déterminé par le projet enfant, pas par `BareTargetFramework`. Une demande directe associant un TFM Windows à un RID non Windows reste une erreur `ZOU1010`. Pour un projet multi-cible mêlant des TFM Windows et non Windows, le filtrage ne sépare pas les TFM et ne supprime pas la variante entière.
- Si un cross-build est effectivement activé pour un agent et que `RuntimePlatform` est vide, la cible initiale `BootCrossBuildCheck` signale une erreur au lieu de produire uniquement des sorties Windows. Indiquer `Platform=x86`, `x64`, `arm64` ou `Win32` ; si `Platform` est vide ou vaut `AnyCPU` ou `Any CPU`, un RID avec une architecture reconnue peut aussi déterminer l'architecture. Le contrôle ne s'applique pas quand le cross-build est désactivé, notamment avec `SkipCrossBuild=true`.

Les indicateurs sont calculés avant la construction éventuelle du RID par `Boot.Runtime.props`. Leur résultat reflète donc notamment le RID présent au moment de l'import de `Boot.CrossBuild.props`.

Pour un agent dont le cross-build est effectivement activé, sans RID préexistant :

| `RuntimePlatform` | `BuildWin` | `BuildOsx` | `BuildLinux` | RID des éléments d'OS, avec les préfixes par défaut |
| --- | --- | --- | --- | --- |
| `x86` | `true` | `false` | `false` | `win-x86` |
| `x64` | `true` | `true` | `true` | `win-x64`, `osx-x64`, `linux-x64` |
| `arm64` | `true` | `true` | `true` | `win-arm64`, `osx-arm64`, `linux-arm64` |
| Vide | `true` | `false` | `false` | Aucun RID ; `ZOU1008` arrête le build. |

## Redistribution et dossiers

[`Redist.props`](../Redist.props) détermine `RedistByRuntime` selon le cross-build, les OS sélectionnés et le contenu de `OutDir`. Lorsque la redistribution par runtime est active, les opérations d'import et de copie peuvent inclure `RuntimeFolder` dans le chemin de destination, par exemple `win-arm64` ou `linux-arm64`. `RedistByFramework` ajoute éventuellement le framework au chemin. Voir [`Redist.ImportProject.targets`](../Redist.ImportProject.targets), [`Redist.ImportFile.targets`](../Redist.ImportFile.targets) et [`Redist.CopyFile.targets`](../Redist.CopyFile.targets).

Les métadonnées `RedistX86Framework`, `RedistX64Framework` et `RedistArm64Framework`, lorsqu'elles sont renseignées, sélectionnent le framework selon l'architecture effective de chaque projet enfant.

## Utilisation avec `zou build`

La commande `zou build` ne fixe pas elle-même de plateforme par défaut. La solution, le projet, le SDK ou d'autres fichiers peuvent déjà l'avoir définie. Pour un agent, en l'absence de plateforme, d'architecture et de RID, le prologue choisit `ZouDefaultPlatform`, qui vaut `x64` par défaut, avec ou sans `--cross`.

```powershell
zou build agent.msbuildproj
zou build projet.sln -x arm64
zou build projet.sln -c "Debug;Release" -x "x64;arm64"
zou build agent.msbuildproj --cross
zou build agent.msbuildproj -x arm64 --cross
```

`-x` transmet `Platform` à MSBuild. Une liste produit une opération par combinaison de configuration et de plateforme. `-r` / `--runtime` transmet un `RuntimeIdentifier` et `--runtime-platform` un `RuntimePlatform` ; chacune de ces options accepte une seule valeur, appliquée à chaque opération. `--cross` transmet `CrossBuild=true` ; la prise en compte effective dépend des règles d'agent et de l'environnement ci-dessus. La commande transmet aussi `RedistByRuntime=true` lorsque `--cross` est demandé ou lorsque plusieurs plateformes sont sélectionnées.

`dotnet build --arch` est différent : cette option sélectionne l'architecture du RID calculé par la CLI .NET. Elle ne représente pas directement la plateforme de solution MSBuild. Avant de combiner plateforme et RID explicites, vérifier leur cohérence.

## Diagnostic

Les diagnostics suivants sont définis dans [`zou.errors.props`](../zou.errors.props) :

| Code | Symbole | Situation |
| --- | --- | --- |
| `ZOU1005` | `ErrorUnsupportedPlatform` | `Platform` contient une valeur non reconnue. |
| `ZOU1006` | `ErrorPlatformRidMismatch` | La plateforme concrète ne correspond pas à l'architecture reconnue du RID d'entrée. |
| `ZOU1007` | `ErrorPlatformRuntimeMismatch` | La plateforme concrète ne correspond pas à `RuntimePlatform`. |
| `ZOU1008` | `ErrorCrossBuildNeedsPlatform` | Un cross-build d'agent est activé sans architecture déterminée. |
| `ZOU1009` | `ErrorRuntimePlatformRidMismatch` | Avec `AnyCPU` ou `Any CPU`, `RuntimePlatform` ne correspond pas à l'architecture reconnue du RID d'entrée. |
| `ZOU1010` | `ErrorWindowsTfmRidMismatch` | Le TFM contient `-windows`, mais le RID explicite ne commence pas par `win`. |

- `zou build <projet> -x arm64 -#` affiche les arguments prévus sans exécuter le build.
- `zou build <agent> -x arm64 --trace redist` active les traces de redistribution. Pour les agents, `TraceAgentProlog` affiche notamment `DebugBootPlatform`, `Platform`, `RuntimePlatform`, les RID et les indicateurs d'OS.
- `dotnet msbuild <projet> -getProperty:Platform,RuntimePlatform,RuntimeIdentifier,RuntimeIdentifiers` permet d'inspecter les propriétés évaluées avec le SDK installé. L'évaluation seule ne remplace pas l'observation d'un build complet, notamment pour les projets multi-cibles et les métadonnées d'items produites par les targets.
- `python -m unittest discover -s tests -p test_platform_runtime.py -v`, lancé à la racine de zou, exécute les tests d'intégration des imports MSBuild avec le SDK .NET installé.
- `python -m unittest discover -s tests -p test_agent_platform_graph.py -v` teste des graphes d'agents synthétiques, sans construire de projet métier. Si la CLI `zou` est installée, le test inclut `zou build` sans option.

Pour le C++, [`private/Cpp.VariousSettings.Default.props`](../private/Cpp.VariousSettings.Default.props) définit notamment `MachineARM64` pour la plateforme `arm64`. Le projet, ses dépendances et la chaîne de compilation doivent néanmoins prendre en charge la plateforme sélectionnée.
