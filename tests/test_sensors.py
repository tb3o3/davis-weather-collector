
import unittest

from app.collector.sensors import convert_loop2_sensors


class TestDavisSensors(unittest.TestCase):

    def setUp(self):
        self.raw_data = {
            "inside_temperature_raw": 705,
            "inside_humidity_raw": 48,
            "outside_temperature_raw": 532,
            "outside_humidity_raw": 64,
            "barometer_raw": 30299,
            "wind_speed_raw_mph": 0,
            "wind_direction_raw_deg": 81,
            "wind_speed_10min_raw": 15,
            "wind_speed_2min_raw": 20,
            "wind_gust_10min_raw": 30,
            "wind_gust_direction_raw_deg": 270,
            "dew_point_raw_f": 41,
            "heat_index_raw_f": 52,
            "wind_chill_raw_f": 53,
            "thsw_index_raw_f": 60,
            "rain_rate_raw": 10,
            "storm_rain_raw": 5,
            "daily_rain_raw": 20,
            "rain_15min_raw": 2,
            "rain_1hour_raw": 8,
            "rain_24hour_raw": 30,
            "absolute_pressure_raw": 29972,
            "altimeter_setting_raw": 30293,
            "uv_index_raw": 5,
            "solar_radiation_raw": 500,
            "daily_et_raw": 100,
        }

    def test_real_sample_conversions(self):
        data = convert_loop2_sensors(self.raw_data)

        self.assertEqual(data["temperature_inside_c"], 21.39)
        self.assertEqual(data["humidity_inside_pct"], 48)
        self.assertEqual(data["temperature_outside_c"], 11.78)
        self.assertEqual(data["humidity_outside_pct"], 64)
        self.assertEqual(data["pressure_hpa"], 1026.04)
        self.assertEqual(data["wind_speed_kmh"], 0.0)

        # La direzione grezza è conservata anche con vento a zero.
        self.assertEqual(data["wind_direction_deg"], 81)

    def test_negative_temperatures(self):
        raw = dict(self.raw_data)
        raw["inside_temperature_raw"] = -100
        raw["outside_temperature_raw"] = -250

        data = convert_loop2_sensors(raw)

        self.assertEqual(data["temperature_inside_c"], -23.33)
        self.assertEqual(data["temperature_outside_c"], -31.67)

    def test_wind_direction_with_wind(self):
        raw = dict(self.raw_data)
        raw["wind_speed_raw_mph"] = 10
        raw["wind_direction_raw_deg"] = 270

        data = convert_loop2_sensors(raw)

        self.assertEqual(data["wind_speed_kmh"], 16.09)
        self.assertEqual(data["wind_direction_deg"], 270)

    def test_invalid_humidity(self):
        raw = dict(self.raw_data)
        raw["inside_humidity_raw"] = 255
        raw["outside_humidity_raw"] = -1

        data = convert_loop2_sensors(raw)

        self.assertIsNone(data["humidity_inside_pct"])
        self.assertIsNone(data["humidity_outside_pct"])

    def test_invalid_pressure(self):
        raw = dict(self.raw_data)
        raw["barometer_raw"] = 0

        data = convert_loop2_sensors(raw)

        self.assertIsNone(data["pressure_hpa"])

    def test_invalid_wind_direction(self):
        raw = dict(self.raw_data)
        raw["wind_direction_raw_deg"] = 0

        data = convert_loop2_sensors(raw)

        self.assertIsNone(data["wind_direction_deg"])

    def test_average_wind_conversions(self):
        data = convert_loop2_sensors(self.raw_data)

        self.assertEqual(data["wind_speed_10min_kmh"], 2.41)
        self.assertEqual(data["wind_speed_2min_kmh"], 3.22)

    def test_wind_gust_conversion(self):
        data = convert_loop2_sensors(self.raw_data)

        self.assertEqual(data["wind_gust_10min_kmh"], 48.28)
        self.assertEqual(data["wind_gust_direction_10min_deg"], 270)
        
    def test_derived_temperature_conversions(self):
        data = convert_loop2_sensors(self.raw_data)

        self.assertEqual(data["dew_point_c"], 5.0)
        self.assertEqual(data["heat_index_c"], 11.11)
        self.assertEqual(data["wind_chill_c"], 11.67)
        self.assertEqual(data["thsw_index_c"], 15.56)

    def test_thsw_missing_values_weewx_compatibility(self):
        for raw_value in (255, 511, 32767, 65535):
            with self.subTest(raw_value=raw_value):
                raw = dict(self.raw_data)
                raw["thsw_index_raw_f"] = raw_value

                data = convert_loop2_sensors(raw)

                self.assertIsNone(data["thsw_index_c"])

    def test_thsw_valid_value(self):
        raw = dict(self.raw_data)
        raw["thsw_index_raw_f"] = 60

        data = convert_loop2_sensors(raw)

        self.assertEqual(data["thsw_index_c"], 15.56)

    def test_missing_derived_temperatures(self):
        raw = dict(self.raw_data)
        raw["dew_point_raw_f"] = 255
        raw["heat_index_raw_f"] = 255
        raw["wind_chill_raw_f"] = 255
        raw["thsw_index_raw_f"] = 32767

        data = convert_loop2_sensors(raw)

        self.assertIsNone(data["dew_point_c"])
        self.assertIsNone(data["heat_index_c"])
        self.assertIsNone(data["wind_chill_c"])
        self.assertIsNone(data["thsw_index_c"])

    def test_rain_conversions(self):
        data = convert_loop2_sensors(self.raw_data)

        self.assertEqual(data["rain_rate_mm_h"], 2.0)
        self.assertEqual(data["storm_rain_mm"], 1.0)
        self.assertEqual(data["daily_rain_mm"], 4.0)
        self.assertEqual(data["rain_15min_mm"], 0.4)
        self.assertEqual(data["rain_1hour_mm"], 1.6)
        self.assertEqual(data["rain_24hour_mm"], 6.0)

    def test_rain_custom_resolution(self):
        data = convert_loop2_sensors(
            self.raw_data,
            rain_resolution_mm=0.254,
        )

        self.assertEqual(data["daily_rain_mm"], 5.08)

    def test_daily_et_conversion(self):
        data = convert_loop2_sensors(self.raw_data)

        self.assertEqual(data["daily_et_mm"], 2.54)

    def test_daily_et_invalid_values(self):
        for raw in (-1, 1.5, None, "100", True):
            with self.subTest(raw=raw):
                data = dict(self.raw_data)
                data["daily_et_raw"] = raw

                converted = convert_loop2_sensors(data)

                self.assertIsNone(converted["daily_et_mm"])

    def test_pressure_variants(self):
        data = convert_loop2_sensors(self.raw_data)

        self.assertEqual(data["absolute_pressure_hpa"], 1014.97)
        self.assertEqual(data["altimeter_setting_hpa"], 1025.84)

    def test_uv_and_solar_radiation(self):
        data = convert_loop2_sensors(self.raw_data)

        self.assertEqual(data["uv_index"], 5)
        self.assertEqual(data["solar_radiation_w_m2"], 500)

    def test_missing_values(self):
        data = convert_loop2_sensors({})

        for value in data.values():
            self.assertIsNone(value)

    def test_invalid_input_type(self):
        with self.assertRaises(TypeError):
            convert_loop2_sensors("not a mapping")


if __name__ == "__main__":
    unittest.main()

