import unittest

from routes.booking_financials import calculate_booking_financials


class BookingFinancialsTests(unittest.TestCase):
    def test_platform_fee_is_deducted_from_customer_price(self):
        self.assertEqual(calculate_booking_financials(1000), {
            "total_price": 1000.0,
            "platform_fee": 50.0,
            "provider_amount": 950.0,
        })

    def test_discounted_total_reduces_customer_price_and_provider_payout(self):
        self.assertEqual(calculate_booking_financials(800), {
            "total_price": 800.0,
            "platform_fee": 40.0,
            "provider_amount": 760.0,
        })


if __name__ == "__main__":
    unittest.main()
