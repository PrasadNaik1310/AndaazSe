"""Status strings shared by cues, calibration and recipes (stored as TEXT columns)."""

# ambiguity_cues.status
CUE_UNRESOLVED = "UNRESOLVED"
CUE_CALIBRATED = "CALIBRATED"

# recipe_ingredients.calibration_status
CALIBRATED = "CALIBRATED"  # helper-confirmed calibration version applied
STATED = "STATED"  # the cook said an explicit amount ("2 cup doodh")
APPROXIMATE = "APPROXIMATE"  # vague amount, no confirmed calibration yet; quantity NULL
UNRESOLVED = "UNRESOLVED"  # shown not said ("itna"), no calibration; quantity NULL

# recipes.status
RECIPE_QUEUED = "QUEUED"
RECIPE_PROCESSING = "PROCESSING"
RECIPE_COMPLETED = "COMPLETED"
RECIPE_FAILED = "FAILED"
