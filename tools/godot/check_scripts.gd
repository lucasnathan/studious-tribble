extends SceneTree
## Compile-checks GDScript files in ONE engine process.
##
## Normally run through `uv run tools/dev.py check [files]`, which parses the output.
## Direct use (engine flags go before `--`):
##   godot --headless --no-header --path . -s res://tools/godot/check_scripts.gd [-- res://a.gd ...]
##
## The work happens in _initialize(), which runs after autoloads are registered, so autoload
## names resolve (unlike `--check-only`). With no paths, every .gd file under res:// is checked,
## except res://addons/, hidden folders and folders that contain a .gdignore or project.godot.
##
## Output: the engine prints each compile error itself, as
##   SCRIPT ERROR: Parse Error: <message>
##      at: GDScript::reload (res://path.gd:LINE)
## This script adds one "CHECK_FAIL <path>" / "CHECK_MISSING <path>" line per bad file and a final
## "CHECK_DONE checked=N failed=M" line. Exit code: 0 if all compiled, 1 otherwise.
## Note: ResourceLoader.load() returns a Script object even when compiling failed, so failure is
## detected with can_instantiate() (false for broken scripts) and is_abstract() (valid but abstract).

const SKIPPED_DIRS: Array[String] = ["res://addons"]


func _initialize() -> void:
	var paths: PackedStringArray = OS.get_cmdline_user_args()
	if paths.is_empty():
		paths = _collect("res://")
	var failed: int = 0
	for path: String in paths:
		if not FileAccess.file_exists(path):
			print("CHECK_MISSING ", path)
			failed += 1
			continue
		var script: Script = ResourceLoader.load(path) as Script
		if script == null:
			print("CHECK_FAIL ", path)
			failed += 1
		elif not script.can_instantiate() and not script.is_abstract():
			print("CHECK_FAIL ", path)
			failed += 1
	print("CHECK_DONE checked=%d failed=%d" % [paths.size(), failed])
	quit(1 if failed > 0 else 0)


func _collect(dir: String) -> PackedStringArray:
	var found: PackedStringArray = []
	for sub: String in DirAccess.get_directories_at(dir):
		var sub_path: String = dir.path_join(sub)
		if sub.begins_with(".") or SKIPPED_DIRS.has(sub_path):
			continue
		if FileAccess.file_exists(sub_path.path_join(".gdignore")):
			continue
		if FileAccess.file_exists(sub_path.path_join("project.godot")):
			continue
		found.append_array(_collect(sub_path))
	for file: String in DirAccess.get_files_at(dir):
		if file.get_extension() == "gd":
			found.append(dir.path_join(file))
	return found
