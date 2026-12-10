"""Constants for the open_window_detection integration."""

DOMAIN = "open_window_detection"

# Config entry fields.
CONF_INDOOR_SENSOR = "indoor_sensor"
CONF_OUTDOOR_SENSOR = "outdoor_sensor"
CONF_HUMIDITY_SENSOR = "humidity_sensor"
CONF_WINDOW_SENSOR = "window_sensor"
CONF_PREDICTOR = "predictor"
CONF_HUMIDITY_SENSITIVITY = "humidity_sensitivity"
CONF_THRESHOLD_OPEN = "threshold_open"
CONF_THRESHOLD_CLOSE = "threshold_close"
CONF_STORAGE_DIR = "storage_dir"
CONF_RETENTION_DAYS = "retention_days"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_MIN_EVENT_INTERVAL = "min_event_interval"
CONF_ML_ENABLED = "ml_enabled"
CONF_ML_MIN_SAMPLES = "ml_min_samples"
CONF_ML_RETRAIN_HOURS = "ml_retrain_hours"

# Defaults (docs/SPECIFICATION.md, FR-1/FR-3/FR-5/FR-6/FR-9).
DEFAULT_PREDICTOR = "comfort_departure"
DEFAULT_HUMIDITY_SENSITIVITY = 0.0
DEFAULT_THRESHOLD_OPEN = 0.55
DEFAULT_THRESHOLD_CLOSE = 0.45
DEFAULT_RETENTION_DAYS = 0
DEFAULT_SCAN_INTERVAL = 300
DEFAULT_MIN_EVENT_INTERVAL = 60
DEFAULT_ML_MIN_SAMPLES = 200
DEFAULT_ML_RETRAIN_HOURS = 24
STORAGE_SUBDIR = "open_window_detection"
HISTORY_FILENAME = "history.db"

# Source validation bounds (NFR-4).
MIN_TEMPERATURE = -60.0
MAX_TEMPERATURE = 80.0
MIN_HUMIDITY = 0.0
MAX_HUMIDITY = 100.0

AGGREGATION_WINDOW_H = 24

# Unique-id suffixes of the entities and the comparison graph (FR-4).
UID_ALGORITHM = "algorithm"
UID_ML = "ml"
UID_PROBABILITY = "probability"
UID_PROBABILITY_ML = "probability_ml"
UID_AGREEMENT = "agreement"
