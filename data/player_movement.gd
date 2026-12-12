class_name PlayerMovement
extends Resource
## Tunable numbers for the player's run and jump.
## Distances in pixels, speeds in px/s, accelerations in px/s², times in seconds.
## Gravity is derived from jump_height and the two jump times, so tune the jump by feel, not by g.

@export_group("Run")
@export_range(0.0, 1000.0, 1.0, "suffix:px/s") var max_speed: float = 110.0
@export_range(0.0, 10000.0, 10.0, "suffix:px/s²") var ground_acceleration: float = 900.0
@export_range(0.0, 10000.0, 10.0, "suffix:px/s²") var ground_deceleration: float = 1100.0
@export_range(0.0, 10000.0, 10.0, "suffix:px/s²") var air_acceleration: float = 650.0
@export_range(0.0, 10000.0, 10.0, "suffix:px/s²") var air_deceleration: float = 450.0

@export_group("Jump")
## Apex height of a full (held) jump, measured at the feet.
@export_range(1.0, 200.0, 0.5, "suffix:px") var jump_height: float = 40.0
## Time from take-off to the apex of a full jump.
@export_range(0.05, 2.0, 0.01, "suffix:s") var time_to_apex: float = 0.38
## Time from the apex back down to take-off height. Shorter than time_to_apex = snappier fall.
@export_range(0.05, 2.0, 0.01, "suffix:s") var time_to_land: float = 0.28
## Vertical speed is multiplied by this when jump is released while rising (variable jump height).
@export_range(0.0, 1.0, 0.05) var jump_cut_multiplier: float = 0.45
@export_range(10.0, 2000.0, 10.0, "suffix:px/s") var max_fall_speed: float = 320.0

@export_group("Forgiveness")
## How long after walking off a ledge a jump still counts.
@export_range(0.0, 0.5, 0.01, "suffix:s") var coyote_time: float = 0.1
## How long a jump press is remembered before landing.
@export_range(0.0, 0.5, 0.01, "suffix:s") var jump_buffer_time: float = 0.12


## Initial vertical velocity of a jump (negative = up).
func jump_velocity() -> float:
	return -2.0 * jump_height / time_to_apex


## Gravity while rising.
func rise_gravity() -> float:
	return 2.0 * jump_height / (time_to_apex * time_to_apex)


## Gravity while falling.
func fall_gravity() -> float:
	return 2.0 * jump_height / (time_to_land * time_to_land)
