LOC = {1: "kitchen", 2: "living_room", 3: "laundry_room", 4: "office", 5: "bathroom",
       6: "outside_north", 7: "ironing_room", 8: "teenager_room", 9: "parents_room"}
CHANNELS = {
    "Appliances": ("energy", "Wh", "house", "energy_meter"),
    "lights":     ("energy", "Wh", "house", "energy_meter"),
}
for i, loc in LOC.items():
    CHANNELS[f"T{i}"]    = ("temperature", "C", loc, "wsn")
    CHANNELS[f"RH_{i}"]  = ("humidity", "%", loc, "wsn")
CHANNELS.update({
    "T_out":       ("temperature", "C",    "outside_station", "weather_station"),
    "Press_mm_hg": ("pressure",    "mmHg", "outside_station", "weather_station"),
    "RH_out":      ("humidity",    "%",    "outside_station", "weather_station"),
    "Windspeed":   ("wind_speed",  "m/s",  "outside_station", "weather_station"),
    "Visibility":  ("visibility",  "km",   "outside_station", "weather_station"),
    "Tdewpoint":   ("dewpoint",    "C",    "outside_station", "weather_station"),
    "rv1":         ("random",      "none", "none", "dataset_random_variable"),
    "rv2":         ("random",      "none", "none", "dataset_random_variable"),
})
