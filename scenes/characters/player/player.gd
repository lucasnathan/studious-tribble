class_name Player
extends CharacterBody2D
## Platformer player: run with acceleration, variable-height jump, coyote time and jump buffer.
## All numbers come from the PlayerMovement resource in `movement`.

signal jumped
signal landed

@export var movement: PlayerMovement

var _coyote_timer: float = 0.0
var _jump_buffer_timer: float = 0.0
var _was_on_floor: bool = false

@onready var _visual: Node2D = $Visual
@onready var _camera: Camera2D = $Camera


func _ready() -> void:
	assert(movement != null, "Player needs a PlayerMovement resource in 'movement'")


func _physics_process(delta: float) -> void:
	var on_floor: bool = is_on_floor()
	_update_timers(delta, on_floor)
	_apply_gravity(delta, on_floor)
	_apply_run(delta, on_floor)
	_try_jump()
	move_and_slide()

	var now_on_floor: bool = is_on_floor()
	if now_on_floor and not _was_on_floor:
		landed.emit()
	_was_on_floor = now_on_floor


## Teleports the player (e.g. after falling out of the level) and clears all motion state.
func respawn(at: Vector2) -> void:
	global_position = at
	velocity = Vector2.ZERO
	_coyote_timer = 0.0
	_jump_buffer_timer = 0.0
	reset_physics_interpolation()
	_camera.reset_smoothing()


func _update_timers(delta: float, on_floor: bool) -> void:
	if on_floor:
		_coyote_timer = movement.coyote_time
	else:
		_coyote_timer = maxf(_coyote_timer - delta, 0.0)

	if Input.is_action_just_pressed("jump"):
		_jump_buffer_timer = movement.jump_buffer_time
	else:
		_jump_buffer_timer = maxf(_jump_buffer_timer - delta, 0.0)


func _apply_gravity(delta: float, on_floor: bool) -> void:
	if on_floor:
		return
	var rising: bool = velocity.y < 0.0
	var gravity: float = movement.rise_gravity() if rising else movement.fall_gravity()
	velocity.y = minf(velocity.y + gravity * delta, movement.max_fall_speed)
	if rising and Input.is_action_just_released("jump"):
		velocity.y *= movement.jump_cut_multiplier


func _apply_run(delta: float, on_floor: bool) -> void:
	var direction: float = Input.get_axis("move_left", "move_right")
	var rate: float
	if is_zero_approx(direction):
		rate = movement.ground_deceleration if on_floor else movement.air_deceleration
	else:
		rate = movement.ground_acceleration if on_floor else movement.air_acceleration
		_visual.scale.x = signf(direction)
	velocity.x = move_toward(velocity.x, direction * movement.max_speed, rate * delta)


func _try_jump() -> void:
	if _jump_buffer_timer <= 0.0 or _coyote_timer <= 0.0:
		return
	velocity.y = movement.jump_velocity()
	_jump_buffer_timer = 0.0
	_coyote_timer = 0.0
	jumped.emit()
