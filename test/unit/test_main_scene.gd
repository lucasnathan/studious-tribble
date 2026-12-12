extends GutTest


func test_main_scene_contains_a_player_and_a_level() -> void:
	var path: String = ProjectSettings.get_setting("application/run/main_scene") as String
	var scene: PackedScene = load(path) as PackedScene
	assert_not_null(scene, "main scene should load: %s" % path)
	var main: Node = scene.instantiate()
	add_child_autofree(main)
	assert_not_null(_find_first(main, func(n: Node) -> bool: return n is Player), "main has a Player")
	assert_not_null(_find_first(main, func(n: Node) -> bool: return n is Level), "main has a Level")


func _find_first(node: Node, matches: Callable) -> Node:
	if matches.call(node):
		return node
	for child: Node in node.get_children():
		var found: Node = _find_first(child, matches)
		if found != null:
			return found
	return null
