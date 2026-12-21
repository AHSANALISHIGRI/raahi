PLATFORM_FEE = 0.05


def calculate_booking_financials(total_price):
    total = round(float(total_price), 2)
    fee = round(total * PLATFORM_FEE, 2)
    return {
        "total_price": total,
        "platform_fee": fee,
        "provider_amount": round(total - fee, 2),
    }
