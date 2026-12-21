import unittest

from routes.pakistan_locations import validate_pakistan_location


class PakistanLocationTests(unittest.TestCase):
    def test_accepts_pakistani_province_and_city(self):
        self.assertIsNone(validate_pakistan_location({
            'province': 'Punjab',
            'city': 'Lahore',
        }, require_province=True, require_city=True))

    def test_rejects_non_pakistani_province(self):
        error = validate_pakistan_location({'province': 'Dubai'})
        self.assertEqual(error, 'province must be a Pakistani province or territory')

    def test_requires_province_and_city_for_gig_listing(self):
        self.assertEqual(
            validate_pakistan_location({}, require_province=True, require_city=True),
            'province is required',
        )

    def test_rejects_coordinates_outside_pakistan(self):
        error = validate_pakistan_location({'lat': 25.2048, 'lng': 55.2708})
        self.assertEqual(error, 'location coordinates must be within Pakistan')

    def test_requires_coordinate_pair(self):
        error = validate_pakistan_location({'lat': 31.5497})
        self.assertEqual(error, 'lat and lng must be provided together')


if __name__ == '__main__':
    unittest.main()
