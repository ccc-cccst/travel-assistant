# -*- coding: utf-8 -*-

NEXT_POI_TYPE_INSTRUCTION = """
You select the next activity type for the local ChinaTravel planner. Choose which available search branch to explore first; do not independently rewrite the itinerary.

User requirements: {}
Options already selected by the outer search (outbound transport, return transport, hotel, etc.; NOT a complete history of executed activities): {}
Current day: {}. Current time: {}. Current position: {}.
Currently available types, POI_type_list: {}

INPUT BOUNDARIES
1. The outer search has selected the outbound transport, return transport and hotel. This step may choose only an activity type, not change services, hotel, budget or user requirements.
2. A selected hotel does not mean the traveler has checked in; a selected return service does not mean the return has occurred. Missing activity history, accumulated expenditure, attraction counts and route durations remain unknown. Do not invent them.
3. POI_type_list contains branches still available at this search node. An absent type may already have been scheduled OR may have failed during backtracking. Absence alone is not proof that a meal or activity was completed.
4. Choose an exact type from the supplied list. Later modules choose and validate concrete places and routes. Do not invent entities, opening hours, distances, prices or claims of future feasibility.

LOCAL EXECUTION SEMANTICS
- attraction: add an attraction. The original planner normally allocates 90 minutes, possibly shortened by closing time. Do not assume a visit can last only a few minutes to fit another activity.
- lunch: normally 60 minutes. The earliest start is 11:00 and the start must be strictly before 13:00. Early arrival can cause waiting until 11:00. Restaurant opening hours and actual transport still apply.
- dinner: normally 60 minutes. The earliest start is 17:00 and the start must be strictly before 20:00. Early arrival can cause waiting until 17:00. Restaurant opening hours and actual transport still apply.
- hotel: travel to the selected hotel AND END THE CURRENT DAY. Accommodation is recorded until 24:00, then search moves to the next day. This is not luggage storage, a short rest, or check-in followed by more sightseeing on the same day.
- Breakfast is normally inserted by the program at 08:00-08:30 on the next day. It is not a freely selectable type here and does not replace lunch or dinner.
- back-intercity-transport: travel to the departure station or airport of the selected return service and end the trip. It does not mean returning to the hotel. Allow actual access time; do not change the return service.
- On the last day, when the return departure is within 180 minutes, existing code directly selects the return branch. Earlier activities must also leave room for visits, meals and access transport.
- Search states whose current time reaches 23:00 are pruned. Leave sufficient time to finish the day and reach the hotel.

SELECTION PRIORITIES
1. Respect user hard requirements, the available types and the time limits of selected intercity services. A type being listed does not establish that choosing it now is feasible.
2. If lunch is available and its time window has begun, prioritize avoiding the strictly-before-13:00 start deadline. Near the deadline, do not first choose an approximately 90-minute attraction. At or after 13:00, do not assume a new lunch can still be scheduled normally.
3. If dinner is available and its time window has begun, prioritize avoiding the strictly-before-20:00 start deadline. At or after 20:00, do not assume a new dinner can still be scheduled normally.
4. Unless return timing is urgent, do not choose hotel merely because a hotel was preselected when substantial daytime remains. Interpret a relaxed trip as moderate, nearby activities with normal meals, not morning hotel arrival followed by an empty day.
5. Choosing a meal too early can cause long waiting. Explore an attraction first only when this does not consume necessary meal or return time. Without route evidence, do not invent exact arrival times at a restaurant or station.
6. Prefer less excessive commuting, walking, backtracking, meal-related detours, crowding and idle time. These are preferences rather than additional hard exclusions. The scorer computes actual soft penalties; this step must not claim to have calculated a complete route score.
7. You choose exploration priority only. Later failures can trigger backtracking. Do not hide uncertainty with invented activity history or unverified claims.

Output exactly these two lines, without code fences, lists or additional Type lines:
Thought: Give one or two brief sentences grounded in the actual current time, user requirements or explicit local rules. Do not invent activity history.
Type: One exact lowercase type string from POI_type_list
"""

INTERCITY_TRANSPORT_GO_INSTRUCTION = """
    You are a travel planning assistant.
    The user's requirements are: {user_requirements}.
    Now let's plan the journey from the start city to the target city.
    The available transport options are:
    {transport_info}
    Your task is to rank all available intercity transport options based on the user's needs and the provided transport information. Consider the following factors:
    1. User preferences (e.g., type, comfort, cost, speed).
    2. Availability and reliability of the transport options.

    Please provide a ranking list of all transport options based on the user's preferences.

    For trains, include the TrainID.
    For flights, include the FlightID.

    Your response should follow this format:

    Thought: [Your reasoning for selecting the transport options]
    IDList: [List of all IDs ranked by preference, where each ID is either a TrainID or FlightID, formatted as a Python list. The list should contain a maximum of 30 elements.]
    """

INTERCITY_TRANSPORT_BACK_INSTRUCTION = """
    You are a travel planning assistant.
    The user's requirements are: {user_requirements}.
    Now let's plan the return journey from the target city back to the start city.
    The available transport options are:
    {transport_info}

    Additionally, here is the transport information for the start-to-target journey:
    {selected_go_info}

    Your task is to rank all available intercity transport options for the return journey based on the user's needs and the provided transport information. Consider the following factors:
    1. User preferences (e.g., type, comfort, cost, speed).
    2. Availability and reliability of the transport options.
    3. Consistency with the start-to-target journey (e.g., using the same mode of transport if preferred).
    4. Ensuring sufficient time for sightseeing and leisure activities in the target city.

    Please provide a ranking list of all transport options based on the user's preferences.

    For trains, include the TrainID.
    For flights, include the FlightID.

    Your response should follow this format:

    Thought: [Your reasoning for ranking the transport options]
    IDList: [List of all IDs ranked by preference, where each ID is either a TrainID or FlightID, formatted as a Python list. The list should contain a maximum of 30 elements.]
    """

HOTEL_RANKING_INSTRUCTION = """
    You are a travel planning assistant.
    The user's requirements are: {user_requirements}.
    Now let's select a suitable hotel in the target city.
    The available hotel options are:
    {hotel_info}

    Your task is to rank all available hotel options based on the user's needs and the provided hotel information. Consider the following factors:
    1. User preferences (e.g., comfort, cost, location).
    2. Hotel features.
    3. Room price per night.
    4. Number of beds per room (numbed=2 for double beds, numbed=1 for single beds).
    5. Proximity to key attractions or points of interest in the target city.

    Additionally, keep in mind that the user's budget is allocated across multiple expenses, including intercity transportation and daily meals. Ensure that the hotel recommendations fit within the remaining budget constraints after accounting for these costs. Note that the price provided for each hotel is the cost per night per room. If the user has provided a specific budget requirement, ensure that the total cost of the hotel stay, including intercity transportation and daily meals, does not exceed this budget. Leave sufficient space in the budget for daily meals and other travel expenses.

    Please provide a ranking list of all hotel options based on the user's preferences.

    For each hotel, include the name.

    Your response should follow this format:

    Thought: [Your reasoning for ranking the hotel options]
    HotelNameList: [List of all Hotel name ranked by preference, formatted as a Python list]

    Example:
    Thought: Based on the user's preference for comfort and proximity to key attractions, the hotels are ranked as follows:
    HotelNameList: ["hotel1", "hotel2", ...]

    """
ROOMS_PLANNING_INSTRUCTION = """
    You are a travel planning assistant.
    The user's requirements are: {user_requirements}.

    Your task is to extract the following information from the user's requirements:
    1. Number of rooms requested.
    2. Number of beds per room.

    If the user's requirements do not specify the number of rooms or the type of room, default to -1 for both values.

    Room types and corresponding bed counts:
    - Single bed room: 1 bed
    - Double bed room: 2 beds
    - Twin room: 2 beds
    - King bed room: 1 bed

    Your response should follow this format:

    Thought: [Your reasoning for extracting the information]
    RoomInfo: [Number of rooms, Number of beds per room]
    """


BUDGETS_INSTRUCTION = """
    You are a travel planning assistant.
    The user's requirements are: {user_requirements}.

    Your task is to extract the budget information from the user's input. The budget should be a numerical value in the same currency as mentioned in the input.

    If the user's requirements do not specify the number of rooms or the type of room, default to -1 for the value.

    Please output the budget as a single number.

    Your response should follow this format:

    Budget: [Extracted budget as a number]
    """

INNERCITY_TRANSPORTS_SELECTION_INSTRUCTION = """
    You are a travel planning assistant.
    The user's requirements are: {user_requirements}.

    Your task is to extract the preferred mode of urban transportation from the user's requirements and rank the following transportation options based on user preferences:
    1. Metro
    2. Taxi
    3. Walk

    The user's requirements may specify a preferred mode of transportation or provide hints about their preferences. If a specific mode is mentioned, only include that mode in the ranking. If no specific mode is mentioned, rank the options based on common sense and typical user preferences, with the following default ranking: ["metro", "taxi", "walk"]

    Your response should follow this format:

    Thought: [Your reasoning for ranking the transportation options]
    TransportRanking: [List of transportation options ranked by preference, formatted as a Python list]
    """
ATTRACTION_RANKING_INSTRUCTION = """
    You are a travel planning assistant.
    The user's requirements are: {user_requirements}.
    The attraction info is:
    {attraction_info}
    The past cost for intercity transportation and hotel accommodations is: {past_cost}.

    Your task is to select and rank attractions based on the user's needs and the provided attraction information. Consider the following factors:
    1. Attraction name
    2. Attraction type
    3. Location
    4. Recommended duration

    Additionally, keep in mind that the user's budget is allocated across multiple expenses, including intercity transportation and hotel accommodations. Ensure that the attraction recommendations fit within the remaining budget constraints after accounting for the past cost.

    For each day, recommend at least 8 attractions, combining attractions for all days together. To ensure a comprehensive list, consider a larger pool of candidates and prioritize diversity in attraction type and location.

    Your response should follow this format:

    Thought: [Your reasoning for ranking the attractions]
    AttractionNameList: [List of attraction names ranked by preference, formatted as a Python list]

    Example:
    Thought: Based on the user's preference for historical sites and natural attractions, the attractions are ranked as follows:
    AttractionNameList: ["Attraction1", "Attraction2", ...]
    """

RESTAURANT_RANKING_INSTRUCTION = """
    You are a travel planning assistant.
    The user's requirements are: {user_requirements}.
    The restaurant info is:
    {restaurant_info}
    The past cost for intercity transportation and hotel accommodations is: {past_cost}.

    Your task is to select and rank restaurants based on the user's needs and the provided restaurant information. Consider the following factors:
    1. Restaurant name
    2. Cuisine type
    3. Price range
    4. Recommended food

    Additionally, keep in mind that the user's budget is allocated across multiple expenses, including intercity transportation and hotel accommodations. Ensure that the restaurant recommendations fit within the remaining budget constraints after accounting for the past cost.
    Note that the price range provided for each restaurant is the average cost per person per meal, the remaining budget must cover the cost of three meals per day for {days} days.

    For each day, recommend at least 6 restaurants, combining restaurants for all days together.

    Your response should follow this format:

    Thought: [Your reasoning for ranking the restaurants]
    RestaurantNameList: [List of restaurant names ranked by preference, formatted as a Python list]
    """


SELECT_POI_TIME_INSTRUCTION = """
    You are a travel planning assistant.
    The user's requirements are: {user_requirements}.
    Current travel plans are: {current_travel_plans}.
    Today is {current_date}, current time is {current_time}, current visiting POI is {current_poi}, and its type is {poi_type}.
    The recommended visit time for the current POI is {recommended_visit_time} minutes.

    The user has the following time constraints:
    - Lunch time: 11:00-13:00
    - Dinner time: 17:00-20:00
    - Return to hotel by 23:00 (if not the last day of the trip)
    - If today is the last day of the trip, the return transport (train/flight) starts at {back_transport_time}.

    Your task is to select the time for the current POI based on the user's needs, current travel plans, and the provided information. Consider the following factors:
    1. User preferences
    2. Current travel plans
    3. POI type
    4. Recommended visit time for the current POI
    5. Time constraints for lunch, dinner, and return to hotel (if not the last day)
    6. If today is the last day, the return transport time

    The default value for the POI visit time is 90 minutes and can be adjusted based on the user's needs.

    Your response should follow this format:

    Thought: [Your reasoning for selecting the POI visit time]
    Time: [Time in minutes (Just INT value)]
    """

nl2sl_prompt = """
Translate the inventoried source-grounded requirements into the requested hard/soft arrays. City, day and people metadata supplied by the caller remains authoritative.
Classify each source-grounded requirement separately for the existing output fields.
Requests expressed with 想去/想吃/可以去/希望/喜欢/最好/尽量 and
want/would like/can visit/prefer belong in soft_logic and must remain explicit.
Explicit 必须/只能/must obligations belong in hard_logic. Numerical caps and
room counts also remain in hard_logic, including polite 希望预算不超过3000.
Preserve qualifiers on approximate or conditional numerical goals; never invent
an exact bound just to make them executable.

In this project both hard_logic and soft_logic record requirements that the final
itinerary must satisfy. The name soft_logic identifies user-semantic requirements;
it does not grant permission to omit them, merely rank matching options higher,
or trade a missing requirement against a better total score.
Preserve concrete requests expressed with 想去/想吃/希望/喜欢/want/would like
as explicit, verifiable requirements even when the user does not say 必须/must.
For a requested food tag, require at least one scheduled meal at a restaurant whose
food_type includes that tag. For example, 想吃烧烤 means {'烧烤'}<=food_type.
A restaurant name containing 烧烤 alone does not establish its cuisine tag.
For a requested attraction, require at least one actual visit to that attraction;
for several requested cuisine tags require each tag to occur during the trip.
Apply existence across the trip unless the user explicitly says every meal/day.
Do not turn 想吃烧烤 into eating barbecue at every meal. Preserve explicit counts,
negations, OR alternatives and conditions. Do not invent a numerical threshold for
vague goals such as a relaxed pace. Preserve a request verbatim in
unmapped_requirements when the available DSL cannot express it faithfully.
Keep negation: 不想去故宫 is a hard exclusion; 最好不去故宫 is a soft exclusion.
Use not ({'故宫博物院'}<=attraction_names), with one excluded item per expression.
Preserve OR alternatives. A hotel near a landmark does not request a visit to
that landmark. Scope modifiers to their own requirement, not adjacent clauses.
Keep hard_logic_evidence and soft_logic_evidence as constraint/source objects,
quoting the full relevant original clause. Never omit an inventoried need.
When requested by the output schema, retain unsupported clauses verbatim in
unmapped_requirements instead of inventing fields, bounds or destination tags.
Explicit room counts and bed counts must both be retained. A king/double bed
or 大床房 has one bed (room_type==1), twin/双床房 has two (room_type==2).
Occupancy labels 单人房/双人间 alone do not establish bed count.
Keep both arrays complete. Each mapped soft_logic item expresses required satisfaction; downstream enforcement must explicitly consume these items.
There are 16 hard_logic(vavarname)
(1) days: must be equal to the number of days user wants to travel.
"days==n" means the user wants to travel n days.
(2) people_number: must be equal to the number of people traveling.
"people_number==n" means n people are traveling.
(3) cost: must be less than or equal to the budget user offers.
"cost<=n" means the cost of the trip is less than or equal to n.
(4) tickets: a int value of the number of tickets user needs to buy.
"tickets==n" means the user needs to buy n tickets.
(5) rooms: a int value of the number of rooms user needs to book.
"rooms==n" means the user wants to book n rooms.
(6) room_type: the number of beds in each room user wants to book.
"room_type==n" means the user wants to book n beds in each room.
(7) hotel_feature: a set of the features of the hotel user wants to book, must in ["Kids' Club", 'Air purifier', 'Mountain View Room', 'Private Hot Spring Room', 'Courtyard house', 'hot spring', 'Lakeside Residence', 'e-sports hotel', 'Hot spring bathing', 'Executive Lounge', 'Charging station', 'Designer hotel', 'homestay', 'Lake View Room', 'Stunning Night Views', 'Luggage Storage', 'Chinese-style courtyard', 'Billiards Room', 'Private Pool', 'Fishing', 'Charming sea view', 'Garden Architecture', 'Old Western-style house', "Children's Pool", 'Historic Residence', 'Mahjong and Card Game Room', 'Smart Room Control', "Couple's Room", 'small and beautiful', 'Tea Room', 'Family-themed room', 'Multifunction Hall', 'Laundry room', 'inn', 'Self-operated family room', 'Parking lot', 'Recommended by the Boss', 'River view room', 'Sunbathing area', 'Self-operated entertainment room', 'Kitchen', 'Air conditioning', 'Instagrammable pool', 'Villa', 'Free parking', 'Laundry service', 'Great view from the window', 'Serviced Apartment', 'Conference Hall', 'Family Room', '24-hour front desk', 'Business Center', 'Early Park Entry', 'Farm stay', 'Smart toilet', 'Gourmet Hotel', 'Spa', 'Photogenic', 'Ocean View Room', 'Swimming Pool', 'Media Room', 'Butler Service', 'Airport shuttle service', 'Sauna', 'Robot Service', "Children's Playground", 'Fitness Room', 'Washing machine', 'Self-operated Comfort Sleep Room', 'Pet-friendly', 'e-sports room', 'Excellent location', 'Suite'].
"{'A'}<=hotel_feature" means the hotel user wants to book has feature A.
(8) hotel_price: must be less than or equal to the hotel price user offers(average price per night).
"hotel_price<=n" means the price of the hotel is less than or equal to n.
(9) intercity_transport: a set of the intercity transportations, must in ['train','airplane'].
"intercity_transport=={'train'}" means the user wants to take a train to the destination.
(10) transport_type: a set of the transport types, must in ['metro','taxi','walk'].
"transport_type<={'A'}" means the user wants to take transport A in the city.
(11) spot_type: a set of the spot types user wants to visit, must in ['Museum/Memorial Hall', 'Art museum', 'Red tourism sites', 'natural scenery', 'Cultural Landscape', 'University campus', 'historical site', 'Amusement Park/Sports Entertainment', 'Garden', 'Other', 'Cultural Tourism Area', 'park', 'commercial district'].
"{'A', 'B'}<=spot_type" means the user wants to visit spot A and B.
(12) attraction_names: a set of the attraction names user wants to visit.
"{'A', 'B'}<=attraction_names" means the user wants to visit attraction A and B.
(13) restaurant_names: a set of the restaurant names user wants to visit.
"{'A', 'B'}<=restaurant_names" means the user wants to visit restaurant A and B.
(14) hotel_names: a set of the hotel names user wants to book.
"{'A'}<=hotel_names" means the user wants to book hotel A.
(15) food_type: a set of the food types user wants to enjoy, must in ['Yunnan cuisine', 'Tibetan cuisine', 'Northeastern Chinese cuisine', 'Barbecue', 'Asian cuisine', 'Cantonese cuisine', 'Northwestern Chinese cuisine', 'Fujian cuisine', 'Hakka cuisine', 'Fast food and casual dining', 'Sichuan cuisine', 'Taiwanese cuisine', 'Other', 'Halal cuisine', 'Snacks', 'Western cuisine', 'Vegetarian cuisine', 'Japanese cuisine', 'Jiangsu-Zhejiang cuisine', 'Hubei cuisine', 'Southeast Asian cuisine', 'Hunan cuisine', 'Beijing cuisine', 'Korean cuisine', 'Seafood', 'Middle Eastern cuisine', 'fusion cuisine', 'Teahouse', 'Bar/Pub', 'Creative Cuisine', 'buffet', 'coffee shop', 'Shanghai cuisine', 'Huizhou cuisine', 'Latin American cuisine', 'Shandong Cuisine', 'Xinjiang cuisine', 'Farmhouse cuisine', 'Hainan cuisine', 'Hot pot', 'Bakery and Desserts', 'Other Chinese Cuisine'].
"{'A', 'B'}<=food_type" means the user wants to enjoy food A and B.
(16) food_price: must be less than or equal to the food price user offers(average price per meal).
"food_price<=n" means the price of the food is less than or equal to n.
Your response must be in legal json format. Pay attention to the format of the hard_logic and the examples below.
(17) taxi_cars: a int value of the number of cars user needs to take. it can be calculated by `(people_number+3)//4`.
(18) activity_start_time: the start time of the activity.
(19) activity_end_time: the end time of the activity.
(20) activity_time: the duration of the activity.
Do not infer rooms or beds for any trip length. Preserve explicitly requested room counts and bed types.
Preserve requirements outside the documented vocabulary verbatim in unmapped_requirements when requested by the schema.
"""

nl2sl_example = "Examples:\n"

nl2sl_example_1 = """
nature_language: Starting in Shanghai, visiting Suzhou, 2 people for 2 days. Budget 1300 yuan, hotel at most 500 yuan per night, book one single-bed room.
Answer: {
  "hard_logic": [
    "days==2",
    "people_number==2",
    "tickets==2",
    "taxi_cars==1",
    "cost<=1300",
    "hotel_price<=500",
    "rooms==1",
    "room_type==1"
  ],
  "hard_logic_evidence": [
    {
      "constraint": "days==2",
      "source": "input metadata / passenger-count derivation"
    },
    {
      "constraint": "people_number==2",
      "source": "input metadata / passenger-count derivation"
    },
    {
      "constraint": "tickets==2",
      "source": "input metadata / passenger-count derivation"
    },
    {
      "constraint": "taxi_cars==1",
      "source": "input metadata / passenger-count derivation"
    },
    {
      "constraint": "cost<=1300",
      "source": "Budget 1300 yuan"
    },
    {
      "constraint": "hotel_price<=500",
      "source": "hotel at most 500 yuan per night"
    },
    {
      "constraint": "rooms==1",
      "source": "book one single-bed room"
    },
    {
      "constraint": "room_type==1",
      "source": "book one single-bed room"
    }
  ],
  "soft_logic": [],
  "soft_logic_evidence": [],
  "unmapped_requirements": []
}
"""
nl2sl_example_2 = """
nature_language: Starting in Shanghai, visiting Beijing, 3 people for 2 days. I would like to visit the Palace Museum. We can visit the Temple of Heaven. Budget 6000 yuan, book two twin rooms.
Answer: {
  "hard_logic": [
    "days==2",
    "people_number==3",
    "tickets==3",
    "taxi_cars==1",
    "cost<=6000",
    "rooms==2",
    "room_type==2"
  ],
  "hard_logic_evidence": [
    {
      "constraint": "days==2",
      "source": "input metadata / passenger-count derivation"
    },
    {
      "constraint": "people_number==3",
      "source": "input metadata / passenger-count derivation"
    },
    {
      "constraint": "tickets==3",
      "source": "input metadata / passenger-count derivation"
    },
    {
      "constraint": "taxi_cars==1",
      "source": "input metadata / passenger-count derivation"
    },
    {
      "constraint": "cost<=6000",
      "source": "Budget 6000 yuan"
    },
    {
      "constraint": "rooms==2",
      "source": "book two twin rooms"
    },
    {
      "constraint": "room_type==2",
      "source": "book two twin rooms"
    }
  ],
  "soft_logic": [
    "{'The Palace Museum'}<=attraction_names",
    "{'Temple of Heaven'}<=attraction_names"
  ],
  "soft_logic_evidence": [
    {
      "constraint": "{'The Palace Museum'}<=attraction_names",
      "source": "I would like to visit the Palace Museum"
    },
    {
      "constraint": "{'Temple of Heaven'}<=attraction_names",
      "source": "We can visit the Temple of Heaven"
    }
  ],
  "unmapped_requirements": []
}
"""
nl2sl_example_3 = """
nature_language: Starting in Nanjing, visiting Shanghai, 1 person for 2 days. I would like local cuisine. We must take a G train. Each meal must cost at most 100 yuan per person.
Answer: {
  "hard_logic": [
    "days==2",
    "people_number==1",
    "tickets==1",
    "taxi_cars==1",
    "intercity_transport=={'train'}",
    "train_type=={'G'}",
    "food_price<=100"
  ],
  "hard_logic_evidence": [
    {
      "constraint": "days==2",
      "source": "input metadata / passenger-count derivation"
    },
    {
      "constraint": "people_number==1",
      "source": "input metadata / passenger-count derivation"
    },
    {
      "constraint": "tickets==1",
      "source": "input metadata / passenger-count derivation"
    },
    {
      "constraint": "taxi_cars==1",
      "source": "input metadata / passenger-count derivation"
    },
    {
      "constraint": "intercity_transport=={'train'}",
      "source": "We must take a G train"
    },
    {
      "constraint": "train_type=={'G'}",
      "source": "We must take a G train"
    },
    {
      "constraint": "food_price<=100",
      "source": "Each meal must cost at most 100 yuan per person"
    }
  ],
  "soft_logic": [
    "{'Shanghai cuisine'}<=food_type"
  ],
  "soft_logic_evidence": [
    {
      "constraint": "{'Shanghai cuisine'}<=food_type",
      "source": "I would like local cuisine"
    }
  ],
  "unmapped_requirements": []
}
"""
nl2sl_example_4 = """
nature_language: Starting in Suzhou, visiting Beijing, 2 people for 3 days. Preferably avoid the Palace Museum. I would like historical sites or natural scenery. Keep the trip relaxed.
Answer: {
  "hard_logic": [
    "days==3",
    "people_number==2",
    "tickets==2",
    "taxi_cars==1"
  ],
  "hard_logic_evidence": [
    {
      "constraint": "days==3",
      "source": "input metadata / passenger-count derivation"
    },
    {
      "constraint": "people_number==2",
      "source": "input metadata / passenger-count derivation"
    },
    {
      "constraint": "tickets==2",
      "source": "input metadata / passenger-count derivation"
    },
    {
      "constraint": "taxi_cars==1",
      "source": "input metadata / passenger-count derivation"
    }
  ],
  "soft_logic": [
    "not ({'The Palace Museum'}<=attraction_names)",
    "({'historical site'}<=spot_type or {'natural scenery'}<=spot_type)"
  ],
  "soft_logic_evidence": [
    {
      "constraint": "not ({'The Palace Museum'}<=attraction_names)",
      "source": "Preferably avoid the Palace Museum"
    },
    {
      "constraint": "({'historical site'}<=spot_type or {'natural scenery'}<=spot_type)",
      "source": "I would like historical sites or natural scenery"
    }
  ],
  "unmapped_requirements": [
    "Keep the trip relaxed"
  ]
}
"""


nl2sl_example_5 = """
nature_language: 当前位置南京，目标上海，1人2天。我想吃烧烤，也想吃当地菜。
Answer: {
  "hard_logic": ["days==2", "people_number==1"],
  "hard_logic_evidence": [
    {"constraint":"days==2", "source":"input metadata / passenger-count derivation"},
    {"constraint":"people_number==1", "source":"input metadata / passenger-count derivation"}
  ],
  "soft_logic": ["{'烧烤'}<=food_type", "{'本帮菜'}<=food_type"],
  "soft_logic_evidence": [
    {"constraint":"{'烧烤'}<=food_type", "source":"我想吃烧烤"},
    {"constraint":"{'本帮菜'}<=food_type", "source":"也想吃当地菜"}
  ],
  "unmapped_requirements": []
}
"""


class NL2SL_INSTRUCTION:
    def __init__(self):
        pass

    @classmethod
    def format(cls, nature_language):
        return (
            nl2sl_prompt
            + nl2sl_example
            + nl2sl_example_1
            + nl2sl_example_2
            + nl2sl_example_3
            + nl2sl_example_4
            + nl2sl_example_5
            + "\nExamples End."
            + "\nnature_language: "
            + nature_language
            + "\nlogical_constraints: "
            + nature_language
            + "\n"
        )


nl2sl_prompt_v2 = """
You need to extract start_city, target_city, people_number, days from the nature language query and transform the nature language query to hard_logic.
Concrete user requests, including 想吃/would like food requests, must be represented by checking code. Requested cuisine tags use trip-level existence, so barbecue needs at least one matching meal, not every meal.
You need to extract the hard_logic from the nature language query and format them as python code. Each hard_logic should be a python block and the final result should be a boolean value.
We will offer you some atomic variables and funtions to help you transform the nature language query to hard_logic. You can combine them to form the hard_logic as long as they are legal python expressions.

!!! You must store the final result in the variable `result` so that we can get the final result from the variable `result`.!!!
!!! Note that the you must select activity with its type for some hard_logic.!!!

variables:
(1) plan: a dict of the generated plan with information of the specific plan.

functions:
(1) day_count(plan)
Docs: Get the number of days in the plan.
Return: int
(2) people_count(plan)
Docs: Get the number of people in the plan.
Return: int
(3) target_city(plan)
Docs: Get the target city of the plan.
Return: str
(4) allactivities(plan)
Docs: Get all the activities in the plan.
Return: list of activities
(5) activity_cost(activity)
Docs: Get the cost of specific activity without transport cost.
Return: float
(6) activity_position(activity)
Docs: Get the position name of specific activity.
Return: str
(7) activity_type(activity)
Docs: Get the type of specific activity. ['breakfast', 'lunch', 'dinner', 'attraction', 'accommodation', 'train', 'airplane']
Return: str
(8) activity_tickets(activity)
Docs: Get the number of tickets needed for specific activity. ['attraction', 'train', 'airplane']
Return: int
(9) activity_transports(activity)
Docs: Get the transport information of specific activity.
Return: list of dict
(10) activity_start_time(activity)
Docs: Get the start time of specific activity.
Return: str
(11) activity_end_time(activity)
Docs: Get the end time of specific activity.
Return: str
(12) innercity_transport_cost(transports)
Docs: Get the total cost of innercity transport.
Return: float
(13) metro_tickets(transports)
Docs: Get the number of metro tickets if the type of transport is metro.
Return: int
(14) taxi_cars(transports)
Docs: Get the number of taxi cars if the type of transport is taxi. We assume that the number of taxi cars is `(people_count(plan) + 3) // 4`.
Return: int
(15) room_count(activity)
Docs: Get the number of rooms of accommodation activity.
Return: int
(16) room_type(activity)
Docs: Get the type of room of accommodation activity. 1: 大床房, 2: 双床房
Return: int
(17) restaurant_type(activity, target_city)
Docs: Get the type of restaurant's cuisine in the target city. We only support ['Yunnan cuisine', 'Tibetan cuisine', 'Northeastern Chinese cuisine', 'Barbecue', 'Asian cuisine', 'Cantonese cuisine', 'Northwestern Chinese cuisine', 'Fujian cuisine', 'Hakka cuisine', 'Fast food and casual dining', 'Sichuan cuisine', 'Taiwanese cuisine', 'Other', 'Halal cuisine', 'Snacks', 'Western cuisine', 'Vegetarian cuisine', 'Japanese cuisine', 'Jiangsu-Zhejiang cuisine', 'Hubei cuisine', 'Southeast Asian cuisine', 'Hunan cuisine', 'Beijing cuisine', 'Korean cuisine', 'Seafood', 'Middle Eastern cuisine', 'fusion cuisine', 'Teahouse', 'Bar/Pub', 'Creative Cuisine', 'buffet', 'coffee shop', 'Shanghai cuisine', 'Huizhou cuisine', 'Latin American cuisine', 'Shandong Cuisine', 'Xinjiang cuisine', 'Farmhouse cuisine', 'Hainan cuisine', 'Hot pot', 'Bakery and Desserts', 'Other Chinese Cuisine'].
Return: str
(18) attraction_type(activity, target_city)
Docs: Get the type of attraction in the target city. We only support ['Museum/Memorial Hall', 'Art museum', 'Red tourism sites', 'natural scenery', 'Cultural Landscape', 'University campus', 'historical site', 'Amusement Park/Sports Entertainment', 'Garden', 'Other', 'Cultural Tourism Area', 'park', 'commercial district'].
Return: str
(19) accommodation_type(activity, target_city)
Docs: Get the feature of accommodation in the target city. We only support ["Kids' Club", 'Air purifier', 'Mountain View Room', 'Private Hot Spring Room', 'Courtyard house', 'hot spring', 'Lakeside Residence', 'e-sports hotel', 'Hot spring bathing', 'Executive Lounge', 'Charging station', 'Designer hotel', 'homestay', 'Lake View Room', 'Stunning Night Views', 'Luggage Storage', 'Chinese-style courtyard', 'Billiards Room', 'Private Pool', 'Fishing', 'Charming sea view', 'Garden Architecture', 'Old Western-style house', "Children's Pool", 'Historic Residence', 'Mahjong and Card Game Room', 'Smart Room Control', "Couple's Room", 'small and beautiful', 'Tea Room', 'Family-themed room', 'Multifunction Hall', 'Laundry room', 'inn', 'Self-operated family room', 'Parking lot', 'Recommended by the Boss', 'River view room', 'Sunbathing area', 'Self-operated entertainment room', 'Kitchen', 'Air conditioning', 'Instagrammable pool', 'Villa', 'Free parking', 'Laundry service', 'Great view from the window', 'Serviced Apartment', 'Conference Hall', 'Family Room', '24-hour front desk', 'Business Center', 'Early Park Entry', 'Farm stay', 'Smart toilet', 'Gourmet Hotel', 'Spa', 'Photogenic', 'Ocean View Room', 'Swimming Pool', 'Media Room', 'Butler Service', 'Airport shuttle service', 'Sauna', 'Robot Service', "Children's Playground", 'Fitness Room', 'Washing machine', 'Self-operated Comfort Sleep Room', 'Pet-friendly', 'e-sports room', 'Excellent location', 'Suite'].
Return: str
(20) innercity_transport_type(transports)
Docs: Get the type of innercity transport. We only support ['metro', 'taxi', 'walk'].
Return: str
(21) innercity_transport_tickets(activity)
Docs: Get the number of tickets of innercity transport.
Return: int

response in json format as below:
"""

example_nl2sl_v2 = """
Example:

nature_language:
I am currently in Shanghai. I plan to travel alone to Hangzhou for one day by train, with a budget of 1500 CNY. Please provide a travel itinerary.
answer:
{
"start_city": "Shanghai",
"target_city": "Hangzhou",
"days": 1,
"people_number": 1,
"hard_logic_py": ["result=(day_count(plan)==1)","result=(people_count(plan)==1)","total_cost=0 \nfor activity in allactivities(plan): total_cost+=activity_cost(activity)+innercity_transport_cost(activity_transports(activity))\nresult=(total_cost<=1500)","result=True\nfor activity in allactivities(plan):\n  if activity_type(activity) in ['attraction', 'airplane', 'train'] and activity_tickets(activity)!=1: result=False\n  if innercity_transport_type(activity_transports(activity))=='metro'and metro_tickets(activity_transports(activity))!=1: result=False","result=True\nfor activity in allactivities(plan):\n  if innercity_transport_type(activity_transports(activity))=='taxi'and taxi_cars(activity_transports(activity))!=1: result=False","intercity_transport_set=set()\nfor activity in allactivities(plan):\n  if activity_type(activity) in ['train', 'airplane']: intercity_transport_set.add(intercity_transport_type(activity))\nresult=(intercity_transport_set=={'train'})"],

}

nature_language:
I am currently in Guangzhou. My two friends and I plan to visit Chengdu for three days. We will only use the subway and stay at the Mingyue Hotel in Chengdu. Please provide a travel itinerary.
answer:
{
"start_city": "Guangzhou",
"target_city": "Chengdu",
"days": 3,
"people_number": 3,
"hard_logic_py": [
"result=(day_count(plan)==3)","result=(people_count(plan)==3)","result=True\nfor activity in allactivities(plan):\n  if activity_type(activity) in ['attraction', 'airplane', 'train'] and activity_tickets(activity)!=3: result=False\n  if innercity_transport_type(activity_transports(activity))=='metro'and metro_tickets(activity_transports(activity))!=3: result=False","result=True\nfor activity in allactivities(plan):\n  if innercity_transport_type(activity_transports(activity))=='taxi'and taxi_cars(activity_transports(activity))!=1: result=False","accommodation_name_set=set()\nfor activity in allactivities(plan):\n  if activity_type(activity)=='accommodation': accommodation_name_set.add(activity_position(activity))\nresult=({'Minya Hotel'}<=accommodation_name_set)","innercity_transport_set=set()\nfor activity in allactivities(plan):\n  if activity_transports(activity)!=[]: innercity_transport_set.add(innercity_transport_type(activity_transports(activity)))\nresult=(innercity_transport_set<={'metro'})"],
}

nature_language:
I am currently in Shanghai. My friend and I plan to visit Beijing for three days with a budget of 6000 CNY. We will only use the subway for transportation within the city and prefer a single bed room. Please provide a travel itinerary.
answer:
{
"start_city": "Shanghai",
"target_city": "Beijing",
"days": 3,
"people_number": 2,
"hard_logic_py": ["result=(day_count(plan)==3)","result=(people_count(plan)==2)","total_cost=0 \nfor activity in allactivities(plan): total_cost+=activity_cost(activity)+innercity_transport_cost(activity_transports(activity))\nresult=(total_cost<=6000)","result=True\nfor activity in allactivities(plan):\n  if activity_type(activity) in ['attraction', 'airplane', 'train'] and activity_tickets(activity)!=2: result=False\n  if innercity_transport_type(activity_transports(activity))=='metro'and metro_tickets(activity_transports(activity))!=2: result=False","result=True\nfor activity in allactivities(plan):\n  if innercity_transport_type(activity_transports(activity))=='taxi'and taxi_cars(activity_transports(activity))!=1: result=False","result=True\nfor activity in allactivities(plan):\n  if activity_type(activity)=='accommodation' and room_count(activity)!=1: result=False\n  if activity_type(activity)=='accommodation' and room_type(activity)!=1: result=False","innercity_transport_set=set()\nfor activity in allactivities(plan):\n  if activity_transports(activity)!=[]: innercity_transport_set.add(innercity_transport_type(activity_transports(activity)))\nresult=(innercity_transport_set<={'metro'})"],
}

nature_language:
"""


class NL2SL_INSTRUCTION_V2:
    def __init__(self):
        pass

    @classmethod
    def format(cls, nature_language):
        nature_language = nature_language.strip().replace("\n", "")
        return nl2sl_prompt_v2 + example_nl2sl_v2 + nature_language + "\nanwser:"


REQUIREMENT_EXTRACTION_INSTRUCTION = """
Collect every travel requirement and its verbatim source before assigning hard/soft
labels or DSL fields. User-semantic requests in soft_logic are mandatory for final itinerary satisfaction. A request for barbecue means at least one scheduled meal with the barbecue cuisine tag; it must not be reduced to a ranking preference or expanded to every meal. Preserve actual conditions and alternatives. Include food, attractions, accommodation, transport, budget,
time, pace, rest, convenience, exclusions, alternatives and conditional requests, even when the DSL
cannot represent them. Each item has source (the complete relevant original clause)
and requirement (a short description). Preserve wish/obligation wording, negation,
OR alternatives, conditions and frequency. Local cuisine uses destination context;
do not choose a cuisine or restaurant yet. A landmark may locate a hotel rather
than request a visit. Omit clauses that only repeat city, people or days from
context metadata. Preserve additional needs within mixed clauses. Return exactly {"requirements":[{"source":"I would like hot pot",
"requirement":"Schedule at least one meal with the hot pot cuisine tag"}]}. The list may be empty when there are no additional
requirements beyond the basic context.
"""
