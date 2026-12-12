extends SceneTree
## Headless smoke run: instantiate a scene, run N frames, fail if any error was logged.
##
## Normally run through `uv run tools/dev.py smoke [res://scene.tscn] [frames]`.
## Direct use (engine flags go before `--`):
##   godot --headless --no-header --fixed-fps 60 --path . -s res://tools/godot/smoke.gd -- res://scene.tscn 300
##
## A Logger (OS.add_logger, Godot 4.5+) counts engine errors, script errors (runtime errors,
## push_error) and shader errors; warnings are ignored. Logger callbacks can arrive from other
## threads, so the counter is guarded by a Mutex and never prints from inside a callback.
## Output: up to MAX_REPORTED "SMOKE_ERROR <where>: <message>" lines, then
## "SMOKE_DONE scene=<path> frames=<n> errors=<n>". Exit code: 0 clean, 1 errors or load failure.

const DEFAULT_FRAMES: int = 300
const MAX_REPORTED: int = 20


class ErrorCounter:
	extends Logger

	var count: int = 0
	var reported: PackedStringArray = []
	var _mutex: Mutex = Mutex.new()

	func _log_error(
		function: String,
		file: String,
		line: int,
		code: String,
		rationale: String,
		_editor_notify: bool,
		error_type: int,
		script_backtraces: Array[ScriptBacktrace]
	) -> void:
		if error_type == ERROR_TYPE_WARNING:
			return
		var where: String = "%s:%d" % [file, line]
		for backtrace: ScriptBacktrace in script_backtraces:
			if backtrace != null and backtrace.get_frame_count() > 0:
				where = "%s:%d" % [backtrace.get_frame_file(0), backtrace.get_frame_line(0)]
				break
		var message: String = rationale if not rationale.is_empty() else code
		if message.is_empty():
			message = function
		_mutex.lock()
		count += 1
		if reported.size() < MAX_REPORTED:
			reported.append("%s: %s" % [where, message.strip_edges()])
		_mutex.unlock()

	func _log_message(_message: String, _error: bool) -> void:
		pass

	func snapshot() -> Array:
		_mutex.lock()
		var result: Array = [count, reported.duplicate()]
		_mutex.unlock()
		return result


var _counter: ErrorCounter = ErrorCounter.new()


func _initialize() -> void:
	OS.add_logger(_counter)
	var args: PackedStringArray = OS.get_cmdline_user_args()
	var scene_path: String = args[0] if args.size() > 0 else ""
	if scene_path.is_empty():
		scene_path = str(ProjectSettings.get_setting("application/run/main_scene", ""))
	var frames: int = DEFAULT_FRAMES
	if args.size() > 1 and args[1].is_valid_int():
		frames = maxi(1, args[1].to_int())
	if scene_path.is_empty():
		_fail("no scene given and application/run/main_scene is not set")
		return
	if not ResourceLoader.exists(scene_path):
		_fail("scene not found: %s" % scene_path)
		return
	var packed: PackedScene = ResourceLoader.load(scene_path) as PackedScene
	if packed == null:
		_fail("could not load scene: %s" % scene_path)
		return
	var instance: Node = packed.instantiate()
	if instance == null:
		_fail("could not instantiate scene: %s" % scene_path)
		return
	root.add_child(instance)
	for _frame: int in frames:
		await process_frame
	_finish(scene_path, frames)


func _fail(reason: String) -> void:
	OS.remove_logger(_counter)
	print("SMOKE_FAIL ", reason)
	quit(1)


func _finish(scene_path: String, frames: int) -> void:
	var snap: Array = _counter.snapshot()
	OS.remove_logger(_counter)
	var errors: int = snap[0]
	var reported: PackedStringArray = snap[1]
	for line: String in reported:
		print("SMOKE_ERROR ", line)
	print("SMOKE_DONE scene=%s frames=%d errors=%d" % [scene_path, frames, errors])
	quit(1 if errors > 0 else 0)
