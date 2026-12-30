# Agents Zou et redistribution

[English](agents-and-redistribution-en.md)

Ce guide présente la composition d'un arbre de projets Zou et le choix des scripts au début et à la fin d'un agent. Les exemples supposent que `zou` est voisin du dossier du projet ; adaptez les chemins relatifs à votre bundle.

## Modèle de projet

| Élément | Responsabilité |
| --- | --- |
| Agent racine | Un `.msbuildproj` invoqué directement, par exemple avec `zou build chemin\racine.msbuildproj`. |
| Agent intermédiaire | Un `.msbuildproj` imbriqué qui sélectionne et invoque d'autres agents ou des feuilles. |
| Feuille | Un projet ou une solution effectivement construit par un agent, comme un `.csproj`, un `.vcxproj`, un `.goproj` ou un `.sln`. |
| `ImportProject` | Un item qui désigne un enfant et peut préciser les propriétés de son invocation. `ImportProject.targets` prépare et invoque les enfants. |
| Redistribution | Les règles qui choisissent les cibles des feuilles et, lorsqu'elles sont activées, répartissent leurs sorties dans les dossiers de redistribution demandés. |

Un agent importe normalement un fichier `.props` près du début, déclare ses enfants ou importe un fichier `.targets` propre au projet, puis importe un fichier `.targets` de fin. Le type d'un agent décrit son propre contexte, pas nécessairement les langages ou plateformes de tous ses descendants.

## Choisir le script de début

| Script | Utilisation | Contexte et cross-build |
| --- | --- | --- |
| `Generic.Forward.props` | L'agent délègue principalement à d'autres agents et n'a pas besoin d'un contexte spécifique à un langage. | Dossiers et paramètres génériques ; désactive l'expansion locale du cross-build. |
| `Generic.Agent.props` | L'agent a besoin d'un contexte générique tout en conservant la possibilité d'une expansion locale du cross-build. | Dossiers et paramètres génériques ; ne force pas lui-même `SkipCrossBuild`. |
| `Cpp.Forward.props` | Un agent de délégation a besoin du contexte C++, par exemple des dossiers ou de la chaîne d'outils C++. | Importe `Cpp.Agent.props` et désactive l'expansion locale du cross-build. |
| `Cs.Forward.props` | Un agent de délégation a besoin du contexte C#, notamment des paramètres de framework et de dossiers. | Importe `Cs.Agent.props` et désactive l'expansion locale du cross-build. |
| `Go.Forward.props` | Un agent de délégation a spécifiquement besoin du contexte Go. | Importe `Go.Agent.props` et désactive l'expansion locale du cross-build. |
| `Goblin.Forward.props` | Un agent de délégation a spécifiquement besoin du contexte Goblin. | Importe `Goblin.Agent.props` et désactive l'expansion locale du cross-build ; les prérequis Goblin restent applicables. |
| `Cpp.Agent.props` | L'agent a besoin des paramètres C++, généralement pour des feuilles natives ou des solutions. | Chaîne d'outils et dossiers C++ ; ne force pas lui-même `SkipCrossBuild`. |
| `Cs.Agent.props` | L'agent a besoin des paramètres C#, généralement pour des feuilles .NET. | Framework et dossiers C# ; ne force pas lui-même `SkipCrossBuild`. |
| `Go.Agent.props` | L'agent a besoin des paramètres Go, généralement pour des feuilles Go. | Outils et dossiers Go ; ne force pas lui-même `SkipCrossBuild`. |
| `Goblin.Agent.props` | L'agent a besoin des paramètres et prérequis propres à Goblin. | Chemins et contrôles Goblin ; ne force pas lui-même `SkipCrossBuild`. |

`Forward` est un rôle, pas un langage distinct : chaque script forward définit `SkipCrossBuild=true` et importe le script agent correspondant. Cela évite de multiplier le travail à ce niveau ; les descendants peuvent toujours sélectionner ou construire plusieurs plateformes. Un agent non-forward permet seulement l'expansion locale lorsque les autres conditions du cross-build sont réunies ; il ne l'active pas à lui seul.

`Agent.props` et `Forward.props` sont des alias de compatibilité de `Generic.Agent.props` et `Generic.Forward.props` ; utilisez les noms génériques explicites dans les nouveaux projets.

## Choisir le script de fin

| Script | Utilisation | Effet |
| --- | --- | --- |
| `Import.targets` | L'agent délègue ou importe sans appliquer lui-même les transformations de redistribution. | Fournit l'import de projets et fichiers et les actions associées. |
| `Pack.targets` | L'agent crée aussi un package, sans ajouter les transformations de redistribution à ce niveau. | Importe `Import.targets` et fournit le packaging. |
| `Redist.Import.targets` | L'agent a besoin des règles de redistribution pour ses propres projets ou fichiers importés, sans créer de package. | Importe `Import.targets`, puis `Redist.targets`. |
| `Redist.Pack.targets` | L'agent a besoin à la fois des règles de redistribution et du packaging. | Importe `Pack.targets`, puis `Redist.targets`. |

Les choix du début et de la fin sont indépendants : par exemple, `Cpp.Agent.props` peut être associé à `Redist.Import.targets`, et `Generic.Forward.props` à `Pack.targets`. Choisissez la fin selon ce que fait **cet agent**, pas seulement selon les langages de ses descendants. Un parent forward peut utiliser `Import.targets` pendant qu'un enfant applique ses propres règles redist. `Redist.targets` influe sur le choix des cibles des feuilles autant que sur les chemins de sortie ; remplacer une fin redist par `Import.targets` ou `Pack.targets` seul n'est pas équivalent.

Les anciennes variantes `Cpp`, `Cs`, `Go` et `Goblin` de `*.Import.targets` et `*.Pack.targets` restent des alias de compatibilité respectivement de `Redist.Import.targets` et `Redist.Pack.targets`. Préférez les noms communs pour les nouveaux projets.

## Contexte, cibles et plateformes

| Paramètre | Signification et priorité |
| --- | --- |
| `ZouRedist` | Sélectionne le layout de redistribution (`true`) ou local (`false`). Un `.msbuildproj` invoqué directement utilise redist par défaut ; un `.vcxproj` utilise le layout local. Un enfant hérite du contexte de son parent sauf si son item `ImportProject` le surcharge. |
| `RedistFolder` | Dossier logique de sortie d'une feuille lorsque le layout redist est actif. `RedistByRuntime` et `RedistByFramework` contrôlent en outre les composants runtime et framework du chemin ; ils n'activent pas le mode redist. |
| `ZouLeafTarget` | Cible par défaut facultative de la branche, `Build` ou `Publish`, transmise aux feuilles. Une métadonnée `Targets` explicite sur une feuille est prioritaire. |
| `Platform` | Plateforme de configuration MSBuild du projet courant, par exemple `x86`, `x64`, `Win32` ou `AnyCPU`. |
| `RuntimePlatform` | Architecture runtime utilisée par Zou ; `Win32` correspond à `x86`. `AnyCPU` peut être associé à une architecture runtime. |
| `RuntimeIdentifier` | OS et architecture du runtime, par exemple `win-x64` ou `linux-arm64`. |
| `ZouDefaultPlatform` | Valeur par défaut choisie avant l'import de l'agent si aucune plateforme, architecture runtime ou RID n'est fourni. Sinon la valeur par défaut de l'agent est `x64`. |
| Métadonnées de plateforme `ImportProject` | Une métadonnée enfant `Platform`, `RuntimePlatform` ou `RuntimeIdentifier` explicite précise le contexte de l'enfant et prime sur les valeurs héritées du parent, y compris les options de commande. Les valeurs explicites incompatibles sont des erreurs. |

Les propriétés du parent décrivent le parent et peuvent sélectionner ses enfants. Les métadonnées d'item décrivent une invocation enfant particulière ; modifier une propriété après l'import de l'agent ne recalcule pas automatiquement les éléments runtime déjà évalués. Lorsqu'une branche change d'architecture, un RID hérité est adapté ; un RID enfant explicite est conservé et sa cohérence vérifiée.

Avec une fin redist, les feuilles .NET utilisent `Publish` par défaut ; les projets C++, Go et les solutions utilisent `Build`. Les agents `.msbuildproj` imbriqués utilisent `Build` par défaut. Pour les autres extensions, le résultat dépend du contexte de l'agent ; vérifiez que la cible existe. En particulier, les feuilles `.goblinproj` actuelles peuvent recevoir `Publish` alors qu'elles ne disposent que de `Build`. Ne supposez pas que choisir un agent Goblin rend cette cible disponible : une cible explicite peut être nécessaire et le layout propre de la feuille doit aussi être vérifié. `ZouLeafTarget` et `Targets` explicite surchargent les valeurs par défaut mais ne créent jamais de cible manquante.

## Exemples

### Déléguer un arbre à deux branches de plateforme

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

Le parent délègue deux fois avec des plateformes enfants explicites, même s'il n'a lui-même qu'une plateforme. Chaque enfant peut utiliser son propre `$(RuntimePlatform)` pour sélectionner ses projets. Ses propres scripts d'agent et de fin déterminent son comportement.

### Publier une feuille .NET dans un dossier de redistribution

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

Un `.msbuildproj` invoqué directement utilise par défaut le layout redist. La feuille .NET utilise `Publish` par défaut, avec `apps\sample` ajouté au chemin de sortie ; la racine et les composants framework/runtime facultatifs dépendent de la configuration environnante. Le même agent peut hériter du mode local d'un parent ; les transformations de chemin redist ne sont alors pas appliquées.

### Créer un package pour un sous-arbre délégué

```xml
<Project DefaultTargets="Build">
  <Import Project="..\zou\Generic.Forward.props" />

  <ItemGroup>
    <ImportProject Include="component.build.msbuildproj" />
  </ItemGroup>

  <Import Project="$(ZouDir)Pack.targets" />
</Project>
```

L'enfant applique les règles de redistribution dont il a besoin. Le parent empaquette ensuite les fichiers produits. Si le parent a lui-même besoin de transformations redist pour ses propres projets ou fichiers importés, utilisez plutôt `Redist.Pack.targets`.

### Définir une valeur par défaut et surcharger un enfant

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

La valeur par défaut ne s'applique que si le parent n'a reçu ni plateforme, ni architecture runtime, ni RID. L'item `legacy` sélectionne explicitement x86 et surcharge le layout et la cible des feuilles hérités pour cette branche. Un `Targets` explicite sur une feuille reste prioritaire.

Pour le diagnostic, `zou build chemin\racine.msbuildproj -p:ZouShowAgentType=true` inclut le type de chaque agent enfant dans le préfixe. Cette option interroge chaque enfant avant sa construction ; ses `InitialTargets` peuvent donc aussi s'exécuter pendant cette interrogation. La plateforme affichée décrit le contexte de l'agent, pas nécessairement toutes les plateformes construites en dessous.

Pour plus de détails, voir [délégation et layout](forwarding-layout-fr.md) et [interactions plateforme et runtime](platform-runtime-interaction-fr.md).
