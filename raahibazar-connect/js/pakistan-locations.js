(function () {
  var provinces = {
    'Punjab': ['Bahawalpur', 'Faisalabad', 'Gujranwala', 'Gujrat', 'Lahore', 'Multan', 'Rawalpindi', 'Sialkot'],
    'Sindh': ['Hyderabad', 'Karachi', 'Larkana', 'Mirpur Khas', 'Nawabshah', 'Sukkur'],
    'Khyber Pakhtunkhwa': ['Abbottabad', 'Bannu', 'Dera Ismail Khan', 'Mardan', 'Peshawar', 'Swat'],
    'Balochistan': ['Gwadar', 'Khuzdar', 'Quetta', 'Turbat'],
    'Islamabad Capital Territory': ['Islamabad'],
    'Gilgit-Baltistan': ['Gilgit', 'Gupis', 'Hunza', 'Skardu'],
    'Azad Jammu and Kashmir': ['Bagh', 'Kotli', 'Muzaffarabad', 'Mirpur']
  };
  var areas = {
    'Islamabad': ['Blue Area', 'F-6', 'F-7', 'G-9', 'G-10', 'I-8'],
    'Karachi': ['Clifton', 'DHA', 'Gulshan-e-Iqbal', 'PECHS', 'Saddar'],
    'Lahore': ['Anarkali', 'DHA', 'Gulberg', 'Johar Town', 'Model Town'],
    'Peshawar': ['Hayatabad', 'University Town'],
    'Quetta': ['Cantt', 'Jinnah Town'],
    'Rawalpindi': ['Bahria Town', 'Commercial Market', 'Saddar']
  };

  window.initPakistanLocationFields = function (provinceId, cityId, cityListId, areaId, areaListId, initialProvince, initialCity) {
    var province = document.getElementById(provinceId);
    var city = document.getElementById(cityId);
    var cityList = document.getElementById(cityListId);
    var area = areaId ? document.getElementById(areaId) : null;
    var areaList = areaListId ? document.getElementById(areaListId) : null;
    if (!province || !city || !cityList) return;

    province.innerHTML = '<option value="">Select province / territory</option>';
    Object.keys(provinces).forEach(function (name) {
      var option = document.createElement('option');
      option.value = name;
      option.textContent = name;
      province.appendChild(option);
    });

    function updateSuggestions() {
      cityList.replaceChildren();
      (provinces[province.value] || []).forEach(function (name) {
        var option = document.createElement('option');
        option.value = name;
        cityList.appendChild(option);
      });
      if (areaList) {
        areaList.replaceChildren();
        (areas[city.value] || []).forEach(function (name) {
          var option = document.createElement('option');
          option.value = name;
          areaList.appendChild(option);
        });
      }
    }

    province.addEventListener('change', updateSuggestions);
    city.addEventListener('input', updateSuggestions);
    province.value = provinces[initialProvince] ? initialProvince : '';
    city.value = initialCity || '';
    updateSuggestions();
    if (area) area.value = area.value || '';
  };
})();
