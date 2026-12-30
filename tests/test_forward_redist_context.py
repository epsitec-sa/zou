"""Exercise layout context across small agent graphs without application builds."""

import json
import pathlib
import shutil
import subprocess
import tempfile
import unittest
from xml.sax.saxutils import quoteattr

ROOT = pathlib.Path(__file__).resolve().parents[1]


def imp(name):
	return f'<Import Project={quoteattr(str(ROOT / name))} />'


class ForwardRedistContextTests(unittest.TestCase):
	def run_graph(self, entry='root.msbuildproj', context=None, leaf_target=None, branch='', leaf=''):
		with tempfile.TemporaryDirectory(prefix='zou-layout-') as tmp:
			folder = pathlib.Path(tmp)
			is_cpp = entry.endswith(('.vcxproj', '.sln'))
			root = f'''<Project DefaultTargets="Build">
{imp('Cpp.Agent.props' if is_cpp else 'Forward.props')}
<ItemGroup><ImportProject Include="child.msbuildproj">{branch}</ImportProject></ItemGroup>
{imp('Cpp.Import.targets' if is_cpp else 'Import.targets')}
</Project>'''
			child = f'''<Project DefaultTargets="Build">
{imp('Cs.Agent.props')}
<ItemGroup><ImportProject Include="leaf.csproj"><RedistFolder>component</RedistFolder>{leaf}</ImportProject></ItemGroup>
{imp('Cs.Import.targets')}
</Project>'''
			source = '''<Project DefaultTargets="Build">
<Target Name="Restore" />
<Target Name="Build"><Message Importance="high" Text="LEAF|Build|$(OutputPath)|$(PublishDir)|$(ZouRedist)" /></Target>
<Target Name="Publish"><Message Importance="high" Text="LEAF|Publish|$(OutputPath)|$(PublishDir)|$(ZouRedist)" /></Target>
</Project>'''
			project = 'root.vcxproj' if entry.endswith('.sln') else entry
			(folder / project).write_text(root, encoding='utf-8')
			if entry.endswith('.sln'):
				(folder / entry).write_text('''Microsoft Visual Studio Solution File, Format Version 12.00
Project("{8BC9CEB8-8B4A-11D0-8D11-00A0C91BC942}") = "root", "root.vcxproj", "{0CF0FBCE-93DF-495E-B6A4-44A53DA587B7}"
EndProject
Global
 GlobalSection(SolutionConfigurationPlatforms) = preSolution
	Debug|x64 = Debug|x64
 EndGlobalSection
 GlobalSection(ProjectConfigurationPlatforms) = postSolution
	{0CF0FBCE-93DF-495E-B6A4-44A53DA587B7}.Debug|x64.ActiveCfg = Debug|x64
	{0CF0FBCE-93DF-495E-B6A4-44A53DA587B7}.Debug|x64.Build.0 = Debug|x64
 EndGlobalSection
EndGlobal
''', encoding='utf-8')
			(folder / 'child.msbuildproj').write_text(child, encoding='utf-8')
			(folder / 'leaf.csproj').write_text(source, encoding='utf-8')
			engine = shutil.which('msbuild') if is_cpp else None
			if is_cpp and not engine:
				self.skipTest('full MSBuild not available')
			command = [engine] if engine else ['dotnet', 'msbuild']
			command += [str(folder / entry), '-nologo', '-v:minimal', '-p:Platform=x64']
			if context is not None:
				command.append(f'-p:ZouRedist={context}')
			if leaf_target is not None:
				command.append(f'-p:ZouLeafTarget={leaf_target}')
			result = subprocess.run(command, cwd=folder, text=True, capture_output=True, check=False)
			self.assertEqual(0, result.returncode, result.stdout + result.stderr)
			lines = [line.strip() for line in result.stdout.splitlines() if 'LEAF|' in line]
			self.assertEqual(1, len(lines), result.stdout + result.stderr)
			parts = lines[0].split('LEAF|', 1)[1].split('|')
			return folder, parts

	def test_direct_and_local_roots_keep_distinct_layouts(self):
		root, parts = self.run_graph()
		self.assertEqual('Publish', parts[0])
		self.assertEqual(root / 'bin' / 'Debug' / 'x64' / 'component', pathlib.Path(parts[2]))
		self.assertEqual('true', parts[3])
		root, parts = self.run_graph(entry='root.vcxproj')
		self.assertEqual('Publish', parts[0])
		self.assertEqual(root / 'bin' / 'Debug' / 'x64', pathlib.Path(parts[2]))
		self.assertEqual('false', parts[3])

	def test_solution_uses_local_layout(self):
		root, parts = self.run_graph(entry='root.sln')
		self.assertEqual('Publish', parts[0])
		self.assertEqual(root / 'bin' / 'Debug' / 'x64', pathlib.Path(parts[2]))
		self.assertEqual('false', parts[3])

	@unittest.skipUnless(shutil.which('msbuild'), 'full MSBuild not available')
	def test_cpp_wrapper_inherits_redist_from_forward_parent(self):
		with tempfile.TemporaryDirectory(prefix='zou-wrapper-') as tmp:
			folder = pathlib.Path(tmp)
			parent = f'''<Project DefaultTargets="Build">
{imp('Forward.props')}
<ItemGroup><ImportProject Include="wrapper.vcxproj" /></ItemGroup>
{imp('Import.targets')}
</Project>'''
			wrapper = f'''<Project DefaultTargets="Build">
{imp('Cpp.Agent.props')}
<ItemGroup><ImportProject Include="child.msbuildproj" /></ItemGroup>
{imp('Cpp.Import.targets')}
</Project>'''
			child = f'''<Project DefaultTargets="Build">
{imp('Cs.Agent.props')}
<ItemGroup><ImportProject Include="leaf.csproj"><RedistFolder>component</RedistFolder></ImportProject></ItemGroup>
{imp('Cs.Import.targets')}
</Project>'''
			leaf = '''<Project><Target Name="Restore" /><Target Name="Publish">
<Message Importance="high" Text="RESULT:$(PublishDir)|$(ZouRedist)" />
</Target></Project>'''
			for name, text in (('root.msbuildproj', parent), ('wrapper.vcxproj', wrapper), ('child.msbuildproj', child), ('leaf.csproj', leaf)):
				(folder / name).write_text(text, encoding='utf-8')
			result = subprocess.run(['dotnet', 'msbuild', str(folder / 'root.msbuildproj'), '-nologo', '-v:minimal', '-p:Platform=x64'], cwd=folder, text=True, capture_output=True, check=False)
			self.assertEqual(0, result.returncode, result.stdout + result.stderr)
			line = next(line for line in result.stdout.splitlines() if 'RESULT:' in line)
			path, context = line.split('RESULT:', 1)[1].split('|')
			self.assertEqual(folder / 'bin' / 'Debug' / 'x64' / 'component', pathlib.Path(path))
			self.assertEqual('true', context)

	def test_branch_mode_and_target_override_parent_options(self):
		root, parts = self.run_graph(context='true', leaf_target='Publish', branch='<ZouRedist>false</ZouRedist><ZouLeafTarget>Build</ZouLeafTarget>')
		self.assertEqual('Build', parts[0])
		self.assertEqual(root / 'bin' / 'Debug' / 'x64', pathlib.Path(parts[1]))
		self.assertEqual('false', parts[3])

	def test_explicit_leaf_target_wins(self):
		_, parts = self.run_graph(leaf_target='Build', leaf='<Targets>Publish</Targets>')
		self.assertEqual('Publish', parts[0])

	def test_leaf_defaults_match_type_and_preserve_explicit_targets(self):
		with tempfile.TemporaryDirectory(prefix='zou-leaf-defaults-') as tmp:
			folder = pathlib.Path(tmp)
			project = f'''<Project DefaultTargets="Build">
{imp('Cpp.Forward.props')}
<ItemGroup>
	<ImportProject Include="module.sln" />
	<ImportProject Include="solution.slnx" />
	<ImportProject Include="native.vcxproj" />
	<ImportProject Include="worker.goproj" />
	<ImportProject Include="app.csproj" />
	<ImportProject Include="explicit.csproj"><Targets>Build</Targets></ImportProject>
</ItemGroup>
{imp('Cpp.Import.targets')}
</Project>'''
			path = folder / 'root.msbuildproj'
			path.write_text(project, encoding='utf-8')
			command = ['dotnet', 'msbuild', str(path), '-nologo', '-v:quiet', '-t:CreateMSBuildProjects', '-getItem:MSBuildProject', '-p:Platform=x64']
			result = subprocess.run(command, cwd=folder, text=True, capture_output=True, check=False)
			self.assertEqual(0, result.returncode, result.stdout + result.stderr)
			items = {item['Identity']: item for item in json.loads(result.stdout)['Items']['MSBuildProject']}
			for name in ('module.sln', 'solution.slnx', 'native.vcxproj', 'worker.goproj', 'explicit.csproj'):
				with self.subTest(name=name):
					self.assertEqual('Build', items[name]['Targets'])
					self.assertEqual('false', items[name]['SelfContained'])
					self.assertFalse(items[name].get('PublishDir'))
			self.assertEqual('Publish', items['app.csproj']['Targets'])
			self.assertEqual('true', items['app.csproj']['SelfContained'])
			self.assertTrue(items['app.csproj']['PublishDir'])

	def test_msbuild_leaf_runs_selected_target(self):
		with tempfile.TemporaryDirectory(prefix='zou-target-') as tmp:
			folder = pathlib.Path(tmp)
			root = f'''<Project DefaultTargets="Build">
{imp('Cs.Agent.props')}
<ItemGroup><ImportProject Include="leaf.goproj"><Targets>Publish</Targets></ImportProject></ItemGroup>
{imp('Cs.Import.targets')}
</Project>'''
			leaf = '''<Project><Target Name="Build"><Message Importance="high" Text="SELECTED:Build" /></Target>
<Target Name="Publish"><Message Importance="high" Text="SELECTED:Publish" /></Target></Project>'''
			(folder / 'root.msbuildproj').write_text(root, encoding='utf-8')
			(folder / 'leaf.goproj').write_text(leaf, encoding='utf-8')
			result = subprocess.run(['dotnet', 'msbuild', str(folder / 'root.msbuildproj'), '-nologo', '-v:minimal'], cwd=folder, text=True, capture_output=True, check=False)
			self.assertEqual(0, result.returncode, result.stdout + result.stderr)
			self.assertIn('SELECTED:Publish', result.stdout)
			self.assertNotIn('SELECTED:Build', result.stdout)

	def test_invalid_branch_context_is_rejected(self):
		with self.assertRaisesRegex(AssertionError, 'invalid ZouRedist'):
			self.run_graph(branch='<ZouRedist>invalid</ZouRedist>')

	def test_pack_contains_published_leaf_in_redist_layout(self):
		with tempfile.TemporaryDirectory(prefix='zou-pack-') as tmp:
			folder = pathlib.Path(tmp)
			root = f'''<Project DefaultTargets="Build">
{imp('Forward.props')}
<ItemGroup><ImportProject Include="child.msbuildproj" /></ItemGroup>
{imp('Pack.targets')}
</Project>'''
			child = f'''<Project DefaultTargets="Build">
{imp('Cs.Agent.props')}
<ItemGroup><ImportProject Include="leaf.csproj"><RedistFolder>component</RedistFolder></ImportProject></ItemGroup>
{imp('Cs.Import.targets')}
</Project>'''
			leaf = '''<Project><Target Name="Restore" /><Target Name="Publish">
<MakeDir Directories="$(PublishDir)" /><WriteLinesToFile File="$(PublishDir)payload.txt" Lines="published" Overwrite="true" />
</Target></Project>'''
			for name, text in (('root.msbuildproj', root), ('child.msbuildproj', child), ('leaf.csproj', leaf)):
				(folder / name).write_text(text, encoding='utf-8')
			command = ['dotnet', 'msbuild', str(folder / 'root.msbuildproj'), '-nologo', '-v:minimal', '-p:Platform=x64', f'-p:PkgBinDir={folder / "package"}', f'-p:PkgDbgDir={folder / "symbols"}']
			result = subprocess.run(command, cwd=folder, text=True, capture_output=True, check=False)
			self.assertEqual(0, result.returncode, result.stdout + result.stderr)
			self.assertEqual('published', (folder / 'package' / 'component' / 'payload.txt').read_text().strip())

	def test_redist_import_aliases_match_canonical_metadata(self):
		with tempfile.TemporaryDirectory(prefix='zou-import-alias-') as tmp:
			folder = pathlib.Path(tmp)
			path = folder / 'root.msbuildproj'
			for context in ('true', 'false'):
				baseline = None
				for name in ('Redist.Import.targets', 'Cpp.Import.targets', 'Cs.Import.targets', 'Go.Import.targets', 'Goblin.Import.targets'):
					with self.subTest(context=context, script=name):
						path.write_text(f'''<Project DefaultTargets="Build">
{imp('Cs.Agent.props')}
<ItemGroup>
	<ImportProject Include="app.csproj"><RedistFolder>component</RedistFolder></ImportProject>
	<ImportProject Include="native.vcxproj" />
	<ImportProject Include="module.sln" />
	<ImportProject Include="worker.goproj" />
</ItemGroup>
{imp(name)}
</Project>''', encoding='utf-8')
						command = ['dotnet', 'msbuild', str(path), '-nologo', '-v:quiet', '-t:CreateMSBuildProjects', '-getItem:MSBuildProject', '-p:Platform=x64', f'-p:ZouRedist={context}']
						result = subprocess.run(command, cwd=folder, text=True, capture_output=True, check=False)
						self.assertEqual(0, result.returncode, result.stdout + result.stderr)
						items = {item['Identity']: item for item in json.loads(result.stdout)['Items']['MSBuildProject']}
						if baseline is None:
							baseline = items
						else:
							self.assertEqual(baseline, items)
						self.assertEqual('Publish', items['app.csproj']['Targets'])
						for leaf in ('native.vcxproj', 'module.sln', 'worker.goproj'):
							self.assertEqual('Build', items[leaf]['Targets'])
						publish = pathlib.Path(items['app.csproj']['PublishDir'])
						self.assertEqual(context == 'true', publish.name == 'component')

	def test_redist_pack_aliases_produce_same_layout(self):
		with tempfile.TemporaryDirectory(prefix='zou-pack-alias-') as tmp:
			base = pathlib.Path(tmp)
			for context in ('true', 'false'):
				for name in ('Redist.Pack.targets', 'Cpp.Pack.targets', 'Cs.Pack.targets', 'Go.Pack.targets', 'Goblin.Pack.targets'):
					with self.subTest(context=context, script=name):
						folder = base / context / name
						folder.mkdir(parents=True)
						root = f'''<Project DefaultTargets="Build">
{imp('Cs.Agent.props')}
<ItemGroup><ImportProject Include="leaf.csproj"><RedistFolder>component</RedistFolder></ImportProject></ItemGroup>
{imp(name)}
</Project>'''
						leaf = '''<Project><Target Name="Restore" /><Target Name="Publish">
<MakeDir Directories="$(PublishDir)" /><WriteLinesToFile File="$(PublishDir)payload.txt" Lines="published" Overwrite="true" />
</Target></Project>'''
						(folder / 'root.msbuildproj').write_text(root, encoding='utf-8')
						(folder / 'leaf.csproj').write_text(leaf, encoding='utf-8')
						command = ['dotnet', 'msbuild', str(folder / 'root.msbuildproj'), '-nologo', '-v:minimal', '-p:Platform=x64', f'-p:ZouRedist={context}', f'-p:PkgBinDir={folder / "package"}', f'-p:PkgDbgDir={folder / "symbols"}']
						result = subprocess.run(command, cwd=folder, text=True, capture_output=True, check=False)
						self.assertEqual(0, result.returncode, result.stdout + result.stderr)
						expected = folder / 'package'
						if context == 'true':
							expected /= 'component'
						self.assertEqual('published', (expected / 'payload.txt').read_text().strip())


if __name__ == '__main__':
	unittest.main()
