PAKISTAN_PROVINCES = {
    'Punjab',
    'Sindh',
    'Khyber Pakhtunkhwa',
    'Balochistan',
    'Islamabad Capital Territory',
    'Gilgit-Baltistan',
    'Azad Jammu and Kashmir',
}


def validate_pakistan_location(data, require_province=False, require_city=False):
    province = str(data.get('province') or '').strip()
    city = str(data.get('city') or '').strip()

    if require_province and not province:
        return 'province is required'
    if province and province not in PAKISTAN_PROVINCES:
        return 'province must be a Pakistani province or territory'
    if require_city and not city:
        return 'city is required'

    lat = data.get('lat')
    lng = data.get('lng')
    if (lat is None) != (lng is None):
        return 'lat and lng must be provided together'
    if lat is not None and lng is not None:
        try:
            latitude = float(lat)
            longitude = float(lng)
        except (TypeError, ValueError):
            return 'location coordinates must be valid numbers'
        if not (23.3 <= latitude <= 37.2 and 60.8 <= longitude <= 77.9):
            return 'location coordinates must be within Pakistan'
    return None
