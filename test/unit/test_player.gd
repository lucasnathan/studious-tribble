extends GutTest

const PLAYER_SCENE: PackedScene = preload("res://scenes/characters/player/player.tscn")

var player: Player


func before_each() -> void:
	player = PLAYER_SCENE.instantiate() as Player
	add_child_autofree(player)


func test_scene_has_player_script_and_movement() -> void:
	assert_not_null(player, "player.tscn root should have the Player script")
	assert_not_null(player.movement, "movement .tres must be assigned in player.tscn")


func test_player_is_on_player_layer_and_collides_with_world() -> void:
	assert_true(player.get_collision_layer_value(2), "player lives on layer 2 (player)")
	assert_true(player.get_collision_mask_value(1), "player collides with layer 1 (world)")


func test_respawn_moves_and_stops_the_player() -> void:
	player.velocity = Vector2(50.0, -120.0)
	player.respawn(Vector2(10.0, 20.0))
	assert_eq(player.global_position, Vector2(10.0, 20.0))
	assert_eq(player.velocity, Vector2.ZERO)
