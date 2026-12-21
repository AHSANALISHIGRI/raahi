import unittest

from routes.gig_search import relevance_score, tokenize_query


class GigSearchTests(unittest.TestCase):
    def test_car_search_matches_driver_gig_but_not_unrelated_gig(self):
        query_tokens = tokenize_query('car')
        driver_gig = {
            'title': 'Private driver',
            'category': 'transport',
            'description': 'Airport pickup and city driving',
            'city': 'Lahore',
            'country': 'Pakistan',
            'keywords': ['chauffeur', 'airport transfer'],
        }
        food_gig = {
            'title': 'Traditional cooking',
            'category': 'food',
            'description': 'Homemade meals',
            'city': 'Lahore',
            'country': 'Pakistan',
            'keywords': ['chef'],
        }

        self.assertGreater(relevance_score(driver_gig, query_tokens), 0)
        self.assertEqual(relevance_score(food_gig, query_tokens), 0)

    def test_place_search_matches_the_gig_location(self):
        query_tokens = tokenize_query('Lahore')
        lahore_gig = {
            'title': 'Local walking guide',
            'category': 'guide',
            'city': 'Lahore',
            'province': 'Punjab',
            'area': 'Walled City',
            'country': 'Pakistan',
        }
        other_city_gig = {
            'title': 'Local walking guide',
            'category': 'guide',
            'city': 'Karachi',
            'country': 'Pakistan',
        }

        self.assertGreater(relevance_score(lahore_gig, query_tokens), 0)
        self.assertEqual(relevance_score(other_city_gig, query_tokens), 0)

    def test_query_stop_words_do_not_hide_search_terms(self):
        self.assertEqual(tokenize_query('services in Lahore'), ['services', 'lahore'])


if __name__ == '__main__':
    unittest.main()
