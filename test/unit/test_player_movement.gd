extends GutTest
## Design invariants of the default PlayerMovement tuning. No exact tuning values here.

var movement: PlayerMovement


func before_each() -> void:
	movement = load("res://data/player_movement.tres") as PlayerMovement


func test_resource_loads_as_player_movement() -> void:
	assert_not_null(movement, "data/player_movement.tres should load as PlayerMovement")


func test_jump_goes_up() -> void:
	assert_lt(movement.jump_velocity(), 0.0, "jump velocity points up (negative y)")


func test_fall_is_not_floatier_than_rise() -> void:
	assert_gt(movement.rise_gravity(), 0.0, "gravity pulls down")
	assert_gte(movement.fall_gravity(), movement.rise_gravity(), "falling is at least as fast as rising")


func test_full_jump_reaches_jump_height() -> void:
	var v: float = movement.jump_velocity()
	var apex: float = v * v / (2.0 * movement.rise_gravity())
	assert_almost_eq(apex, movement.jump_height, 0.01, "derived gravity and velocity give the configured apex")


func test_jump_cut_shortens_the_jump() -> void:
	assert_between(movement.jump_cut_multiplier, 0.0, 0.99, "releasing jump early must reduce upward speed")


func test_forgiveness_windows_stay_short() -> void:
	assert_between(movement.coyote_time, 0.01, 0.25, "coyote time is a small grace window")
	assert_between(movement.jump_buffer_time, 0.01, 0.25, "jump buffer is a small grace window")


func test_ground_control_is_snappier_than_air_control() -> void:
	assert_gte(movement.ground_acceleration, movement.air_acceleration)
