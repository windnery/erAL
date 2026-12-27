from typing import Any

from data.data_loader import load_maps

MAP_DB: dict[str, dict[str, dict[str, Any]]] = load_maps()

SLEEP_LOC: dict[str, list[str]] = {
    'home': ['bedroom'],
}

WORK_LOC: dict[str, list[str]] = {
    'office': ['desk'],
}

def locations_with_tag(tag: str) -> dict[str, list[str]]:
    """从地图节点标签生成活动地点索引。"""
    locations: dict[str, list[str]] = {}
    for region, nodes in MAP_DB.items():
        for key, node in nodes.items():
            if tag in node.get("tags", []):
                locations.setdefault(region, []).append(key)
    return locations


CAN_SIT_LOC = locations_with_tag("can_sit")
# 员工房由本局地图按开局动态添加，未开放时寻路会排除不存在的节点。
CAN_SIT_LOC['shop_street'].append('akashi_quarters')
CAN_QUEUE_LOC = locations_with_tag("can_queue")
CAN_EAT_LOC = locations_with_tag("can_eat")
CAN_PICNIC_LOC = locations_with_tag("can_picnic")
CAN_CANTEEN_CHAT_LOC = locations_with_tag("can_canteen_chat")
CAN_GATHER_LOC = {region: ['common_hall'] for region, nodes in CAN_CANTEEN_CHAT_LOC.items()
                  if region.endswith('_dorm') and 'common_hall' in nodes}
CAN_READ_LOC = locations_with_tag("can_read")
GARDEN_LOC = locations_with_tag("can_garden")
BIRD_LOC = locations_with_tag("can_tend_birds")
CAN_SNACK_LOC = locations_with_tag("can_snack")
CAN_CAFE_LOC = locations_with_tag("can_cafe")
CAN_SNACK_SHOP_LOC = locations_with_tag("can_snack_shop")
CAN_DESSERT_SHOP_LOC = locations_with_tag("can_dessert_shop")
CAN_WORKOUT_LOC = locations_with_tag("can_workout")
CAN_SEA_WATCH_LOC = locations_with_tag("can_sea_watch")
CAN_ARCADE_LOC = locations_with_tag("can_arcade")
CAN_TABLETOP_LOC = locations_with_tag("can_tabletop")
CAN_FISH_LOC = locations_with_tag("can_fish")
CAN_SKY_WATCH_LOC = locations_with_tag("can_sky_watch")
CAN_BEACHCOMB_LOC = locations_with_tag("can_beachcomb")
CAN_SNOWMAN_LOC = locations_with_tag("can_snowman")
CAN_SUNBATHE_LOC = locations_with_tag("can_sunbathe")
CAN_STARGAZE_LOC = locations_with_tag("can_stargaze")
CAN_CINEMA_LOC = locations_with_tag("can_cinema")
CAN_KARAOKE_LOC = locations_with_tag("can_karaoke")
CAN_INSTRUMENT_LOC = {**CAN_GATHER_LOC, "park": ["pavilion"], "entertainment_center": ["karaoke"]}
CAN_DRINK_LOC = {**CAN_GATHER_LOC, "canteen": ["private_room"], "entertainment_center": ["karaoke"]}
CAN_NATURE_WATCH_LOC = locations_with_tag("can_nature_watch")
CAN_SWIM_LOC = locations_with_tag("can_swim")
CAN_BASKETBALL_LOC = locations_with_tag("can_basketball")
CAN_TENNIS_LOC = locations_with_tag("can_tennis")
CAN_SHOWER_LOC = locations_with_tag("can_shower")
CAN_BATH_LOC = locations_with_tag("can_bath")
PUBLIC_NAP_LOC = locations_with_tag("can_nap")
NAP_LOC = {**PUBLIC_NAP_LOC, 'home': ['living_room', 'bedroom']}

# CAN_SIT_LOC: dict[str, list[str]] = {
#     'home': ['living_room', 'bedroom', 'kitchen'],
#     'office': ['desk'],
#     'canteen': ['hall', 'private_room'],
#     'eagle_union_dorm': ["laffey_room", "oklahoma_room", "nevada_room", "langley_room", "bogue_room", "ranger_room", "omaha_room", "raleigh_room", "pensacola_room", "cassin_room", "downes_room", "craven_room", "mccall_room", "aulick_room", "foote_room", "spence_room", "enterprise_room", "cleveland_room", "saratoga_room", "lexington_room", "yorktown_room", "hornet_room", "san_diego_room", "helena_room", "eldridge_room", "hammann_room", "arizona_room", "pennsylvania_room", "south_dakota_room", "california_room", "tennessee_room", "portland_room", "indianapolis_room", "chicago_room", "houston_room", "wichita_room", "northampton_room", "brooklyn_room", "atlanta_room", "juneau_room", "phoenix_room", "vestal_room", "fletcher_room", "thatcher_room", "charles_ausburne_room", "gridley_room", "maury_room", "sims_room", "long_island_room"],
#     'ironblood_dorm': ["z23_room", "konigsberg_room", "karlsruhe_room", "koln_room", "prinz_eugen_room", "z1_room", "leipzig_room"],
#     'royal_dorm': ["javelin_room", "leander_room", "hermes_room", "bulldog_room", "beagle_room", "cygnet_room", "comet_room", "crescent_room", "foxhound_room", "queen_elizabeth_room", "warspite_room", "hood_room", "illustrious_room", "unicorn_room", "ark_royal_room", "nelson_room", "rodney_room", "renown_room", "repulse_room", "york_room", "exeter_room", "london_room", "suffolk_room", "norfolk_room", "kent_room", "shropshire_room", "dorsetshire_room", "galatea_room", "arethusa_room", "ajax_room", "achilles_room", "amazon_room", "juno_room", "fortune_room", "glowworm_room", "erebus_room", "terror_room"],
#     'sakura_dorm': ["ayanami_room", "shiranui_room", "akashi_room", "furutaka_room", "kako_room", "akagi_room", "kaga_room", "souryuu_room", "hiryuu_room", "houshou_room", "shouhou_room", "takao_room", "fusou_room", "yamashiro_room", "yuudachi_room", "shigure_room", "shiratsuyu_room", "kagerou_room"],
#     'dragon_empiry_dorm': ["ning_hai_room", "ping_hai_room", "zhenhai_room"],
#     'northern_parliament_dorm': ["avrora_room"],
#     'shop_street': ['shop'],
# }

HAVE_BED_LOC: dict[str, list[str]] = {
    'home': ['living_room', 'bedroom', 'secretary_room'],
    'shop_street': ['akashi_quarters'],
    'eagle_union_dorm': ["laffey_room", "oklahoma_room", "nevada_room", "langley_room", "bogue_room", "ranger_room", "omaha_room", "raleigh_room", "pensacola_room", "cassin_room", "downes_room", "craven_room", "mccall_room", "aulick_room", "foote_room", "spence_room", "enterprise_room", "cleveland_room", "saratoga_room", "lexington_room", "yorktown_room", "hornet_room", "san_diego_room", "helena_room", "eldridge_room", "hammann_room", "arizona_room", "pennsylvania_room", "south_dakota_room", "california_room", "tennessee_room", "portland_room", "indianapolis_room", "chicago_room", "houston_room", "wichita_room", "northampton_room", "brooklyn_room", "atlanta_room", "juneau_room", "phoenix_room", "vestal_room", "fletcher_room", "thatcher_room", "charles_ausburne_room", "gridley_room", "maury_room", "sims_room", "long_island_room"],
    'ironblood_dorm': ["z23_room", "konigsberg_room", "karlsruhe_room", "koln_room", "prinz_eugen_room", "z1_room", "leipzig_room"],
    'royal_dorm': ["javelin_room", "leander_room", "hermes_room", "bulldog_room", "beagle_room", "cygnet_room", "comet_room", "crescent_room", "foxhound_room", "queen_elizabeth_room", "warspite_room", "hood_room", "illustrious_room", "unicorn_room", "ark_royal_room", "nelson_room", "rodney_room", "renown_room", "repulse_room", "york_room", "exeter_room", "london_room", "suffolk_room", "norfolk_room", "kent_room", "shropshire_room", "dorsetshire_room", "galatea_room", "arethusa_room", "ajax_room", "achilles_room", "amazon_room", "juno_room", "fortune_room", "glowworm_room", "erebus_room", "terror_room"],
    'sakura_dorm': ["ayanami_room", "shiranui_room", "akashi_room", "furutaka_room", "kako_room", "akagi_room", "kaga_room", "souryuu_room", "hiryuu_room", "houshou_room", "shouhou_room", "takao_room", "fusou_room", "yamashiro_room", "yuudachi_room", "shigure_room", "shiratsuyu_room", "kagerou_room"],
    'dragon_empiry_dorm': ["ning_hai_room", "ping_hai_room", "zhenhai_room"],
    'northern_parliament_dorm': ["avrora_room"],
}
