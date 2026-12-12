extends GutTest
## Integration checks in the real test level: the player stands, jumps and respawns.

const LEVEL_SCENE: PackedScene = preload("res://scenes/levels/test_level/test_level.tscn")

var level: Level
var player: Player


func before_each() -> void:
	level = LEVEL_SCENE.instantiate() as Level
	add_child_autofree(level)
	player = level.player


func after_each() -> void:
	Input.action_release("jump")
	Input.action_release("move_right")


func test_player_lands_on_the_ground() -> void:
	await wait_physics_frames(20)
	assert_true(player.is_on_floor(), "player standing at the spawn should be on the floor")


func test_jump_lifts_the_player_and_brings_it_back() -> void:
	await wait_physics_frames(10)
	var ground_y: float = player.global_position.y
	Input.action_press("jump")
	await wait_physics_frames(10)
	assert_lt(player.global_position.y, ground_y - 4.0, "player rises after pressing jump")
	Input.action_release("jump")
	await wait_physics_frames(90)
	assert_true(player.is_on_floor(), "player lands again")


func test_running_moves_the_player_right() -> void:
	await wait_physics_frames(10)
	var start_x: float = player.global_position.x
	Input.action_press("move_right")
	await wait_physics_frames(20)
	assert_gt(player.global_position.x, start_x + 4.0, "move_right moves the player right")


func test_falling_below_the_limit_respawns_at_spawn() -> void:
	player.global_position = Vector2(player.global_position.x, level.fall_limit_y + 10.0)
	await wait_physics_frames(2)
	assert_lt(player.global_position.y, level.fall_limit_y, "player was brought back above the fall limit")
