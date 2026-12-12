class_name Level
extends Node2D
## Shared script for every level: knows the player and its spawn point,
## and respawns the player after a fall below fall_limit_y.

@export var player: Player
@export var spawn: Marker2D
## Y (in level coordinates, +Y is down) below which the player counts as fallen out.
@export var fall_limit_y: float = 320.0


func _ready() -> void:
	assert(player != null and spawn != null, "Level needs 'player' and 'spawn' assigned")


func _physics_process(_delta: float) -> void:
	if player.global_position.y > fall_limit_y:
		player.respawn(spawn.global_position)
