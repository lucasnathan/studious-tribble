extends SceneTree
## Windowed screenshot: instantiate a scene, wait N frames, save the viewport as a PNG.
##
## Normally run through `uv run tools/dev.py shot [res://scene.tscn] [frames] [--out PATH]`.
## Direct use (NOT headless: the headless renderer produces no pixels; a window opens briefly):
##   godot --no-header --fixed-fps 60 --path . -s res://tools/godot/screenshot.gd -- res://scene.tscn C:/abs/out.png 60
##
## Output: "SHOT_OK <path>" or "SHOT_FAIL <reason>". Exit code: 0 saved, 1 failure, 2 headless.

const DEFAULT_FRAMES: int = 60


func _initialize() -> void:
	var args: PackedStringArray = OS.get_cmdline_user_args()
	if DisplayServer.get_name() == "headless":
		print("SHOT_FAIL screenshots need a window and a GPU renderer: do not pass --headless")
		quit(2)
		return
	if args.size() < 2:
		print("SHOT_FAIL usage: -- <res://scene.tscn> <absolute/out.png> [frames]")
		quit(1)
		return
	var scene_path: String = args[0]
	var out_path: String = args[1]
	var frames: int = DEFAULT_FRAMES
	if args.size() > 2 and args[2].is_valid_int():
		frames = maxi(1, args[2].to_int())
	var packed: PackedScene = ResourceLoader.load(scene_path) as PackedScene
	if packed == null:
		print("SHOT_FAIL could not load scene: ", scene_path)
		quit(1)
		return
	var instance: Node = packed.instantiate()
	if instance == null:
		print("SHOT_FAIL could not instantiate scene: ", scene_path)
		quit(1)
		return
	root.add_child(instance)
	for _frame: int in frames:
		await process_frame
	await RenderingServer.frame_post_draw
	var image: Image = root.get_texture().get_image()
	if image == null or image.is_empty():
		print("SHOT_FAIL the viewport returned an empty image")
		quit(1)
		return
	var err: Error = image.save_png(out_path)
	if err != OK:
		print("SHOT_FAIL save_png(%s) returned error %d" % [out_path, err])
		quit(1)
		return
	print("SHOT_OK ", out_path)
	quit(0)
