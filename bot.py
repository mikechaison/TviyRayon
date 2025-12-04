import asyncio
import os
import math
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
import aiohttp
import googlemaps
from dotenv import load_dotenv

load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN")
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
gmaps = googlemaps.Client(key=GOOGLE_API_KEY)

categories = ["shops", "restaurants", "entertainment", "sport", "parks"]

TYPE_MAPPING = {
    "shops": [
        "supermarket",
        "convenience_store"
    ],
    "restaurants": [
        "restaurant", 
        "cafe", 
        "bakery", 
        "bar", 
        "meal_takeaway"
    ],
    "entertainment": [
        "movie_theater",
        "bowling_alley",
        "amusement_park",
        "museum",
        "zoo",
        "art_gallery"
    ],
    "sport": [
        "gym", 
        "stadium", 
        "swimming_pool"
    ],
    "parks": [
        "park"
    ],
    "transport": [
        "bus_station",
        "subway_station",
        "train_station",
        "transit_station",
    ],
}

class UserState(StatesGroup):
    location_saved = State()

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    await message.answer("Привіт! Напиши мені будь-яку адресу, і я знайду її на карті.")

@dp.message(F.text)
async def handle_address(message: types.Message, state: FSMContext):
    address = message.text
    
    try:
        geocode_result = gmaps.geocode(address)
        
        if geocode_result:
            result = geocode_result[0]
            location = result['geometry']['location']
            lat = location['lat']
            lng = location['lng']
            formatted_address = result['formatted_address']
            
            city = None
            district = None
            
            for component in result['address_components']:
                types = component['types']
                
                if 'locality' in types:
                    city = component['long_name']
                
                if 'sublocality' in types or 'sublocality_level_1' in types:
                    district = component['long_name']
                
                if district is None and 'neighborhood' in types:
                    district = component['long_name']

            response_text = f"📍 <b>Адреса знайдена!</b>"
            
            if city:
                response_text += f"\n\n<b>Місто:</b> {city}"
            if district:
                response_text += f"\n<b>Район:</b> {district}"
            response_text += f"\n<b>Адреса:</b> {formatted_address}"

            await state.update_data(
                lat=lat, 
                lng=lng, 
                address_text=response_text # Зберігаємо весь сформований текст про адресу
            )

            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🛒 Магазини", callback_data="shops"), InlineKeyboardButton(text="🍽 Ресторани", callback_data="restaurants")],
                [InlineKeyboardButton(text="🎡 Розваги", callback_data="entertainment"), InlineKeyboardButton(text="🏃 Спорт", callback_data="sport")],
                [InlineKeyboardButton(text="🌳 Парки", callback_data="parks"), InlineKeyboardButton(text="🚍 Транспорт", callback_data="transport")],
                [InlineKeyboardButton(text="🍃 Екологія", callback_data="ecology"), InlineKeyboardButton(text="⬅️ Назад", callback_data="back")],
            ])

            await message.answer(response_text, parse_mode="HTML", reply_markup=keyboard)
            await message.answer_location(latitude=lat, longitude=lng)
        else:
            await message.answer("Google не знайшов такої адреси 🤷‍♂️")
            
    except Exception as e:
        await message.answer(f"Сталася помилка: {str(e)}")

@dp.callback_query(F.data == "back_to_menu")
async def back_to_main_menu(callback: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    saved_text = data.get("address_text", "📍 Оберіть категорію:")

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🛒 Магазини", callback_data="shops"), InlineKeyboardButton(text="🍽 Ресторани", callback_data="restaurants")],
        [InlineKeyboardButton(text="🎡 Розваги", callback_data="entertainment"), InlineKeyboardButton(text="🏃 Спорт", callback_data="sport")],
        [InlineKeyboardButton(text="🌳 Парки", callback_data="parks"), InlineKeyboardButton(text="🚍 Транспорт", callback_data="transport")],
        [InlineKeyboardButton(text="🍃 Екологія", callback_data="ecology"), InlineKeyboardButton(text="⬅️ Назад", callback_data="back")],
    ])

    await callback.message.edit_text(saved_text, parse_mode="HTML", reply_markup=keyboard)


@dp.callback_query(F.data == "back")
async def cancel_search(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text("Пошук завершено 🔍\nНапишіть нову адресу, щоб почати знову.")

def calculate_distance(lat1, lon1, lat2, lon2):
    R = 6371000
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)

    a = math.sin(delta_phi / 2)**2 + \
        math.cos(phi1) * math.cos(phi2) * \
        math.sin(delta_lambda / 2)**2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    return R * c

async def handle_nearest(message: types.Message, lat, lng, place_type, sort_by="distance"):
    location = (lat, lng)
    radius = 1000
    max_results = 10
    
    unique_places = {} 

    place_types=TYPE_MAPPING[place_type]

    try:
        for p_type in place_types:
            try:
                response = gmaps.places_nearby(
                    location=location,
                    radius=radius,
                    type=p_type
                )
                results = response.get('results', [])
                
                for place in results:
                    pid = place['place_id']
                    if pid not in unique_places:
                        place_lat = place['geometry']['location']['lat']
                        place_lng = place['geometry']['location']['lng']
                        place['my_distance'] = calculate_distance(lat, lng, place_lat, place_lng)
                        
                        unique_places[pid] = place
            except Exception as e:
                print(f"Помилка з типом {p_type}: {e}")
                continue

        all_results = list(unique_places.values())

        if not all_results:
            await message.answer("На жаль, нічого не знайдено поруч 😔")
            return

        if sort_by == "distance":
            sorted_results = sorted(all_results, key=lambda x: x['my_distance'], reverse=False)
            sort_text = "за відстанню"
        elif sort_by == "rating":
            sorted_results = sorted(all_results, key=lambda x: x.get('rating', 0), reverse=True)
            sort_text = "за рейтингом"
        
        limited_results = sorted_results[:max_results]

        msg = f"<b>Топ місць {sort_text}:</b>\n\n"

        for i, place in enumerate(limited_results, 1):
            name = place.get('name')
            rating = place.get('rating', 'N/A')
            dist = int(place.get('my_distance')) 
            place_lat = place['geometry']['location']['lat']
            place_lng = place['geometry']['location']['lng']
            
            place_id = place.get('place_id')
            map_link = f"https://www.google.com/maps/place/?q=place_id:{place_id}"
            if not place_id:
                map_link = f"https://www.google.com/maps/search/?api=1&query={place_lat},{place_lng}"
            
            msg += f"{i}. <a href='{map_link}'><b>{name}</b></a>\n"
            msg += f"📏 {dist} м | ⭐️ {rating}\n\n"
        
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="📏 За відстанню", callback_data=f"sort_dist_{place_type}"), 
                InlineKeyboardButton(text="⭐️ За рейтингом", callback_data=f"sort_rating_{place_type}")
            ],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="back_to_menu")]
        ])

        try:
            await message.edit_text(msg, parse_mode="HTML", reply_markup=keyboard, disable_web_page_preview=True)
        except:
            await message.answer(msg, parse_mode="HTML", reply_markup=keyboard, disable_web_page_preview=True)

    except Exception as e:
        await message.edit_text(f"Виникла помилка: {e}")

async def handle_nearest_transport(message: types.Message, lat, lng):
    location = (lat, lng)
    radius = 1000
    place_types = TYPE_MAPPING["transport"]

    stations = {
        "train_station" : "Залізничні станції",
        "bus_station" : "Автостанції",
        "transit_station" : "Зупинки громадського транспорту",
        "subway_station" : "Станції метро"
    }

    msg = f"<b>Транспорт в цьому районі</b>\n"

    try:
        for p_type in place_types:
            try:
                response = gmaps.places_nearby(
                    location=location,
                    radius=radius,
                    type=p_type
                )
                results = response.get('results', [])
                if results:
                    msg += f"\n<b>{stations[p_type]}:</b>\n"
                else:
                    msg += f"\n<b>{stations[p_type]}:</b> <em>Відсутні</em>\n"
                
                for place in results:
                    place_lat = place['geometry']['location']['lat']
                    place_lng = place['geometry']['location']['lng']
                    place['my_distance'] = calculate_distance(lat, lng, place_lat, place_lng)

                    name = place.get('name')
                    place_id=place.get('place_id')
                    dist = int(place.get('my_distance')) 
                    
                    map_link = f"https://www.google.com/maps/place/?q=place_id:{place_id}"
                    if not place_id:
                        map_link = f"https://www.google.com/maps/search/?api=1&query={place_lat},{place_lng}"
                    
                    msg += f"<a href='{map_link}'><b>{name}</b></a> | 📏 {dist} м\n"

            except Exception as e:
                print(f"Помилка з типом {p_type}: {e}")
                continue
                
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="⬅️ Назад", callback_data="back_to_menu")]
            ])

            try:
                await message.edit_text(msg, parse_mode="HTML", reply_markup=keyboard, disable_web_page_preview=True)
            except:
                await message.answer(msg, parse_mode="HTML", reply_markup=keyboard, disable_web_page_preview=True)

    except Exception as e:
        await message.edit_text(f"Виникла помилка: {e}")

async def handle_ecology(message: types.Message, lat, lng):
    url = f"https://airquality.googleapis.com/v1/currentConditions:lookup?key={GOOGLE_API_KEY}"
    
    payload = {
        "location": {
            "latitude": lat,
            "longitude": lng
        },
        "extraComputations": [
            "HEALTH_RECOMMENDATIONS",
            "DOMINANT_POLLUTANT_CONCENTRATION", 
            "POLLUTANT_CONCENTRATION", 
            "LOCAL_AQI"
        ],
        "universalAqi": True,
        "languageCode": "uk"
    }

    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(url, json=payload) as resp:
                if resp.status != 200:
                    error_text = await resp.text()
                    await message.answer(f"Не вдалося отримати дані від Google")
                    return
                
                data = await resp.json()

        indexes = data.get('indexes', [])
        uaqi_info = next((item for item in indexes if item["code"] == "uaqi"), None)
        
        if not uaqi_info:
            uaqi_info = indexes[0]

        aqi_value = uaqi_info.get('aqi')
        category = uaqi_info.get('category')
        
        emoji = "🟢"
        if aqi_value > 50: emoji = "🟡"
        if aqi_value > 70: emoji = "🟠"
        if aqi_value > 80: emoji = "🔴"
        if aqi_value > 90: emoji = "🟣"

        pollutants = data.get('pollutants', [])
        pollutant_str = ""
        
        for p in pollutants:
            code = p.get('code')
            conc = p.get('concentration', {}).get('value')
            units = p.get('concentration', {}).get('units')

            if units=="PARTS_PER_BILLION":
                units = "ч/млрд"
            else:
                units = "мг/м³"
            
            if code == "pm25":
                pollutant_str += f"🌫 <b>PM2.5:</b> {conc} {units}\n"
            elif code == "pm10":
                pollutant_str += f"🌫 <b>PM10:</b> {conc} {units}\n"
            elif code == "no2":
                pollutant_str += f"🚗 <b>NO2:</b> {conc} {units}\n"

        recommendation = ""
        health_recs = data.get('healthRecommendations', {})
        if health_recs:
            recommendation = health_recs.get('generalPopulation', 'Дані відсутні.')

        msg = f"<b>🌍 Екологія</b>\n\n"
        
        msg += f"<b>🍃 Якість повітря (AQI):</b> {emoji} {aqi_value} / 100\n"
        msg += f"📊 Категорія: <b>{category}</b>\n\n"
        
        if pollutant_str:
            msg += f"<b>🔬 Концентрація речовин:</b>\n{pollutant_str}\n"
        
        if recommendation:
            msg += f"<i>💡 {recommendation}</i>\n"

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="back_to_menu")]
        ])

        await message.edit_text(msg, parse_mode="HTML", reply_markup=keyboard)

    except Exception as e:
        await message.edit_text("Виникла помилка при отриманні даних.")

@dp.callback_query(F.data.in_(categories))
async def process_category(callback: types.CallbackQuery, state: FSMContext):
    selected_category = callback.data

    data = await state.get_data()
    lat = data.get("lat")
    lng = data.get("lng")

    if not lat or not lng:
        await callback.message.answer("Будь ласка, надішліть локацію ще раз.")
        return

    await handle_nearest(callback.message, lat, lng, selected_category, sort_by="distance")

@dp.callback_query(F.data == "transport")
async def process_transport(callback: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    lat = data.get("lat")
    lng = data.get("lng")

    if not lat or not lng:
        await callback.message.answer("Будь ласка, надішліть локацію ще раз.")
        return

    await handle_nearest_transport(callback.message, lat, lng)

@dp.callback_query(F.data == "ecology")
async def process_ecology(callback: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    lat = data.get("lat")
    lng = data.get("lng")

    if not lat or not lng:
        await callback.message.answer("Будь ласка, надішліть локацію ще раз.")
        return

    await handle_ecology(callback.message, lat, lng)

@dp.callback_query(F.data.startswith("sort_"))
async def process_sorting(callback: types.CallbackQuery, state: FSMContext):
    parts = callback.data.split("_")
    
    sort_mode = "distance" if parts[1] == "dist" else "rating"
    place_type = parts[2]

    data = await state.get_data()
    lat = data.get("lat")
    lng = data.get("lng")

    if lat and lng:
        await handle_nearest(callback.message, lat, lng, place_type, sort_by=sort_mode)

async def main():
    print("Бот запущено...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())