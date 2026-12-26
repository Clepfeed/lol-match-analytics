/* global Chart */

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

const PLACEHOLDER =
  "data:image/svg+xml;charset=utf-8," +
  encodeURIComponent(
    '<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64"><rect width="64" height="64" rx="12" fill="#1b2431"/><text x="32" y="40" font-size="22" fill="#637086" text-anchor="middle" font-family="sans-serif">?</text></svg>'
  );

const QUEUE_ORDER = [
  "Solo/Duo",
  "Flex",
  "Normal Draft",
  "Normal Blind",
  "Quickplay",
  "ARAM",
  "Arena",
];

const ROLE_ORDER = ["TOP", "JUNGLE", "MID", "BOTTOM", "SUPPORT", "UNKNOWN"];
const ROLE_LABELS = {
  TOP: "Top",
  JUNGLE: "Jungle",
  MID: "Mid",
  BOTTOM: "Bot",
  SUPPORT: "Support",
  UNKNOWN: "Unknown",
};
const ROLE_SHORT = {
  TOP: "TOP",
  JUNGLE: "JNG",
  MID: "MID",
  BOTTOM: "BOT",
  SUPPORT: "SUP",
  UNKNOWN: "UNK",
};

const FILTER_FIELDS = [
  { key: "champion", label: "Champion", type: "select" },
  { key: "position", label: "Role", type: "select" },
  { key: "queue_short", label: "Queue", type: "select" },
  { key: "result", label: "Result", type: "select" },
  { key: "side", label: "Side", type: "select" },
  { key: "patch", label: "Patch", type: "select" },
  { key: "lane_opponent", label: "Lane opponent", type: "select" },
  { key: "game_mode", label: "Game mode", type: "select" },
  { key: "date_key", label: "Date", type: "date" },
  { key: "kda", label: "KDA", type: "number" },
  { key: "kills", label: "Kills", type: "number" },
  { key: "deaths", label: "Deaths", type: "number" },
  { key: "assists", label: "Assists", type: "number" },
  { key: "kill_participation_pct", label: "Kill participation %", type: "number" },
  { key: "cspm", label: "CS / min", type: "number" },
  { key: "gpm", label: "Gold / min", type: "number" },
  { key: "cs", label: "CS", type: "number" },
  { key: "gold_earned", label: "Gold earned", type: "number" },
  { key: "damage_to_champions", label: "Damage to champions", type: "number" },
  { key: "team_damage_pct", label: "Team damage %", type: "number" },
  { key: "vision_score", label: "Vision score", type: "number" },
  { key: "duration_seconds", label: "Duration (sec)", type: "number" },
  { key: "score", label: "CPI score", type: "number" },
  { key: "cpi_laning", label: "CPI Laning", type: "number" },
  { key: "cpi_economy", label: "CPI Economy", type: "number" },
  { key: "cpi_combat", label: "CPI Combat", type: "number" },
  { key: "cpi_discipline", label: "CPI Discipline", type: "number" },
  { key: "cpi_objectives", label: "CPI Objectives", type: "number" },
  { key: "deaths_before_objective_60s", label: "Deaths before objective", type: "number" },
  { key: "solo_deaths", label: "Solo deaths", type: "number" },
  { key: "isolated_deaths", label: "Isolated deaths", type: "number" },
  { key: "bounties_collected", label: "Bounties collected", type: "number" },
  { key: "bounties_given", label: "Bounties given", type: "number" },
  { key: "turret_plates_taken", label: "Turret plates", type: "number" },
  { key: "gold_diff_at_15", label: "Gold diff @15", type: "number" },
  { key: "cs_diff_at_15", label: "CS diff @15", type: "number" },
  { key: "level_diff_at_15", label: "Level diff @15", type: "number" },
  { key: "team_gold_diff_at_15", label: "Team gold diff @15", type: "number" },
  { key: "dragons_team_at_31", label: "Dragons @31", type: "number" },
  { key: "barons_team_at_31", label: "Barons @31", type: "number" },
  { key: "towers_team_at_31", label: "Towers @31", type: "number" },
  { key: "inhibs_team_at_31", label: "Inhibitors @31", type: "number" },
  // Telemetry: lane pressure 0-15m
  { key: "ally_jg_top_presence_15_pct", label: "Ally JG top presence %", type: "number" },
  { key: "ally_jg_mid_presence_15_pct", label: "Ally JG mid presence %", type: "number" },
  { key: "ally_jg_bot_presence_15_pct", label: "Ally JG bot presence %", type: "number" },
  { key: "enemy_jg_top_presence_15_pct", label: "Enemy JG top presence %", type: "number" },
  { key: "enemy_jg_mid_presence_15_pct", label: "Enemy JG mid presence %", type: "number" },
  { key: "enemy_jg_bot_presence_15_pct", label: "Enemy JG bot presence %", type: "number" },
  { key: "ally_sup_top_presence_15_pct", label: "Ally SUP top presence %", type: "number" },
  { key: "ally_sup_mid_presence_15_pct", label: "Ally SUP mid presence %", type: "number" },
  { key: "ally_sup_bot_presence_15_pct", label: "Ally SUP bot presence %", type: "number" },
  { key: "enemy_sup_top_presence_15_pct", label: "Enemy SUP top presence %", type: "number" },
  { key: "enemy_sup_mid_presence_15_pct", label: "Enemy SUP mid presence %", type: "number" },
  { key: "enemy_sup_bot_presence_15_pct", label: "Enemy SUP bot presence %", type: "number" },
  { key: "ally_jg_my_lane_presence_15_pct", label: "Ally JG my lane %", type: "number" },
  { key: "enemy_jg_my_lane_presence_15_pct", label: "Enemy JG my lane %", type: "number" },
  { key: "ally_sup_my_lane_presence_15_pct", label: "Ally SUP my lane %", type: "number" },
  { key: "enemy_sup_my_lane_presence_15_pct", label: "Enemy SUP my lane %", type: "number" },
  { key: "my_lane_support_balance_15_pct", label: "My lane support balance %", type: "number" },
  { key: "ally_jg_my_lane_kp_15", label: "Ally JG my lane KP @15", type: "number" },
  { key: "enemy_jg_my_lane_kp_15", label: "Enemy JG my lane KP @15", type: "number" },
  { key: "ally_sup_my_lane_kp_15", label: "Ally SUP my lane KP @15", type: "number" },
  { key: "enemy_sup_my_lane_kp_15", label: "Enemy SUP my lane KP @15", type: "number" },
  { key: "sup_roam_presence_15_pct", label: "SUP roam presence %", type: "number" },
  { key: "sup_mid_top_presence_15_pct", label: "SUP mid+top presence %", type: "number" },
  { key: "jg_lane_pressure_15_pct", label: "JG lane pressure %", type: "number" },
  // Telemetry: early tempo & mechanics
  { key: "had_afk_teammate", label: "Had AFK teammate (4v5)", type: "boolean" },
  { key: "lane_minions_first_10m", label: "Lane minions first 10m", type: "number" },
  { key: "jungle_cs_first_10m", label: "Jungle CS first 10m", type: "number" },
  { key: "enemy_jg_monsters_stolen", label: "Enemy JG monsters stolen", type: "number" },
  { key: "scuttle_crab_kills", label: "Scuttle crab kills", type: "number" },
  { key: "max_cs_adv_lane_opp", label: "Max CS adv vs lane opp", type: "number" },
  { key: "max_lvl_lead_lane_opp", label: "Max level lead vs lane opp", type: "number" },
  { key: "early_laning_adv", label: "Early laning gold/exp adv", type: "number" },
  { key: "laning_adv", label: "Laning phase gold/exp adv", type: "number" },
  { key: "effective_heal_and_shielding", label: "Effective heal & shielding", type: "number" },
  { key: "save_ally_from_death", label: "Save ally from death", type: "number" },
  { key: "immobilize_and_kill_with_ally", label: "Immobilize & kill with ally", type: "number" },
  { key: "control_ward_river_enemy_half_pct", label: "Control ward river/enemy half %", type: "number" },
  { key: "vision_score_adv_lane_opp", label: "Vision score adv vs lane opp", type: "number" },
  { key: "dodge_skillshots_small_window", label: "Dodge skillshots (small window)", type: "number" },
  { key: "land_skillshots_early", label: "Land skillshots early", type: "number" },
  { key: "outnumbered_kills", label: "Outnumbered kills", type: "number" },
  { key: "kills_on_laners_early_jg", label: "Kills on laners early (JG)", type: "number" },
  { key: "kills_on_other_lanes_early", label: "Kills on other lanes early", type: "number" },
  { key: "epic_monster_steals", label: "Epic monster steals", type: "number" },
  // Telemetry: death cost, resets & macro
  { key: "dead_time_seconds", label: "Dead time (sec)", type: "number" },
  { key: "dead_time_pct", label: "Dead time %", type: "number" },
  { key: "opp_cs_during_my_deaths", label: "Opp CS during my deaths", type: "number" },
  { key: "opp_gold_during_my_deaths", label: "Opp gold during my deaths", type: "number" },
  { key: "hoarding_1400g_minutes_pct", label: "Hoarding 1400g minutes %", type: "number" },
  { key: "recalls_estimated_count", label: "Recalls estimated", type: "number" },
  { key: "first_dragon_presence", label: "First dragon presence", type: "boolean" },
  { key: "first_voidgrubs_presence", label: "First voidgrubs presence", type: "boolean" },
  { key: "enemy_half_presence_after_15_pct", label: "Enemy half presence 15m+ %", type: "number" },
  { key: "avg_dist_to_nearest_ally_after_15", label: "Avg dist to nearest ally 15m+", type: "number" },
];

const SORT_FIELDS = [
  { key: "game_start_timestamp", label: "Date", type: "number" },
  ...FILTER_FIELDS,
  { key: "win", label: "Win", type: "boolean" },
  { key: "champion", label: "Champion", type: "text" },
  { key: "lane_opponent", label: "Lane opponent", type: "text" },
  { key: "queue_short", label: "Queue", type: "text" },
  { key: "position", label: "Role", type: "text" },
];

const DETAIL_GROUPS = [
  {
    title: "CPI score",
    fields: [
      ["score", "CPI"],
      ["cpi_laning", "Laning"],
      ["cpi_economy", "Economy"],
      ["cpi_combat", "Combat"],
      ["cpi_discipline", "Discipline"],
      ["cpi_objectives", "Objectives"],
      ["cpi_weak_link_pen", "Weak link penalty"],
      ["cpi_team_context", "Team context"],
      ["cpi_bounty_adj", "Bounty / clutch impact"],
      ["cpi_dgr", "DGR"],
      ["cpi_reason", "Reason"],
    ],
  },
  {
    title: "Combat",
    fields: [
      ["kills", "Kills"],
      ["deaths", "Deaths"],
      ["assists", "Assists"],
      ["kda", "KDA"],
      ["kill_participation_pct", "Kill participation"],
      ["solo_kills", "Solo kills"],
      ["first_blood_kill", "First blood kill"],
      ["first_blood_assist", "First blood assist"],
      ["first_blood_victim", "First blood victim"],
      ["damage_to_champions", "Damage to champions"],
      ["team_damage_pct", "Team damage share"],
      ["damage_taken_pct", "Team damage taken"],
      ["damage_self_mitigated", "Damage self mitigated"],
      ["total_cc_dealt_sec", "CC dealt (sec)"],
      ["time_ccing_others", "Time CCing others"],
    ],
  },
  {
    title: "Economy",
    fields: [
      ["gold_earned", "Gold earned"],
      ["gpm", "Gold / min"],
      ["team_gold_pct", "Team gold share"],
      ["cs", "CS"],
      ["cspm", "CS / min"],
      ["gold_unspent_at_death_avg", "Unspent gold at death"],
    ],
  },
  {
    title: "Vision",
    fields: [
      ["vision_score", "Vision score"],
      ["wards_placed", "Wards placed"],
      ["wards_cleared", "Wards cleared"],
      ["control_wards_bought", "Control wards bought"],
    ],
  },
  {
    title: "Objectives",
    fields: [
      ["turret_plates_taken", "Turret plates taken"],
      ["opp_turret_plates_taken", "Opponent plates taken"],
      ["first_tower_kill", "First tower kill"],
      ["first_tower_assist", "First tower assist"],
      ["damage_to_turrets", "Damage to turrets"],
      ["dragons_team_at_31", "Dragons (team)"],
      ["dragons_enemy_at_31", "Dragons (enemy)"],
      ["barons_team_at_31", "Barons (team)"],
      ["barons_enemy_at_31", "Barons (enemy)"],
      ["heralds_team_at_31", "Heralds (team)"],
      ["heralds_enemy_at_31", "Heralds (enemy)"],
      ["voidgrubs_team_at_31", "Voidgrubs (team)"],
      ["voidgrubs_enemy_at_31", "Voidgrubs (enemy)"],
      ["towers_team_at_31", "Towers (team)"],
      ["towers_enemy_at_31", "Towers (enemy)"],
      ["inhibs_team_at_31", "Inhibitors (team)"],
      ["inhibs_enemy_at_31", "Inhibitors (enemy)"],
    ],
  },
  {
    title: "Deaths & mistakes",
    fields: [
      ["first_death_timestamp", "First death"],
      ["first_death_seconds", "First death (sec)"],
      ["deaths_before_objective_60s", "Deaths before objective"],
      ["isolated_deaths", "Isolated deaths"],
      ["solo_deaths", "Solo deaths"],
      ["deaths_by_enemy_jungler_at_15", "Deaths by enemy jungler @15"],
      ["bounties_collected", "Bounties collected"],
      ["bounties_given", "Bounties given"],
      ["team_kill_bounties_total", "Team kill bounties"],
      ["teammates_bounties_total", "Teammate kill bounties"],
      ["teammates_bounties_with_me", "Teammate bounties with me"],
      ["teammates_bounties_without_me", "Teammate bounties without me"],
      ["team_bounties_with_me", "Team kill bounties with me"],
      ["team_bounties_without_me", "Team kill bounties without me"],
      ["team_bounties_presence_pct", "Team bounties presence %"],
      ["team_kill_bounties_count", "Team kill bounties count"],
      ["teammates_bounties_with_me_count", "Teammate bounties with me (count)"],
      ["teammates_bounties_without_me_count", "Teammate bounties without me (count)"],
      ["team_objective_bounties_total", "Team objective bounties"],
      ["team_bounties_total", "Team bounties total"],
    ],
  },
  {
    title: "Tempo & spikes",
    fields: [
      ["level_6_timestamp", "Level 6"],
      ["level_6_seconds", "Level 6 (sec)"],
      ["item_1_completed_timestamp", "Item 1 completed"],
      ["item_2_completed_timestamp", "Item 2 completed"],
      ["item_1_time_diff_vs_opp", "Item 1 diff vs opponent"],
      ["item_1_time_diff_vs_opp_sec", "Item 1 diff (sec)"],
    ],
  },
  {
    title: "Lane & team",
    fields: [
      ["position", "Role"],
      ["lane_opponent", "Lane opponent"],
      ["side", "Side"],
      ["patch", "Patch"],
      ["game_mode", "Game mode"],
      ["queue_name", "Queue"],
      ["kills_at_15", "Kills @15"],
      ["deaths_at_15", "Deaths @15"],
      ["assists_at_15", "Assists @15"],
      ["opp_kills_at_15", "Opponent kills @15"],
      ["opp_deaths_at_15", "Opponent deaths @15"],
      ["opp_assists_at_15", "Opponent assists @15"],
      ["opp_kills_on_me_at_15", "Opponent kills on me @15"],
      ["opp_kills_on_teammates_at_15", "Opponent kills on teammates @15"],
      ["team_kills_at_15", "Team kills @15"],
      ["team_deaths_at_15", "Team deaths @15"],
      ["gold_diff_at_15", "Gold diff @15"],
      ["cs_diff_at_15", "CS diff @15"],
      ["level_diff_at_15", "Level diff @15"],
      ["team_gold_diff_at_15", "Team gold diff @15"],
      ["top_gold_diff_at_15", "Top gold diff @15"],
      ["jungle_gold_diff_at_15", "Jungle gold diff @15"],
      ["mid_gold_diff_at_15", "Mid gold diff @15"],
      ["bottom_gold_diff_at_15", "Bottom gold diff @15"],
      ["support_gold_diff_at_15", "Support gold diff @15"],
      ["kills_at_31", "Kills @31"],
      ["deaths_at_31", "Deaths @31"],
      ["assists_at_31", "Assists @31"],
      ["opp_kills_at_31", "Opponent kills @31"],
      ["opp_deaths_at_31", "Opponent deaths @31"],
      ["opp_assists_at_31", "Opponent assists @31"],
      ["opp_kills_on_me_at_31", "Opponent kills on me @31"],
      ["opp_kills_on_teammates_at_31", "Opponent kills on teammates @31"],
      ["team_kills_at_31", "Team kills @31"],
      ["team_deaths_at_31", "Team deaths @31"],
      ["team_gold_diff_at_31", "Team gold diff @31"],
      ["top_gold_diff_at_31", "Top gold diff @31"],
      ["jungle_gold_diff_at_31", "Jungle gold diff @31"],
      ["mid_gold_diff_at_31", "Mid gold diff @31"],
      ["bottom_gold_diff_at_31", "Bottom gold diff @31"],
      ["support_gold_diff_at_31", "Support gold diff @31"],
      ["reached_31m", "Reached 31m"],
      ["cs_at_31", "CS @31"],
      ["gold_at_31", "Gold @31"],
      ["level_at_31", "Level @31"],
      ["gold_diff_at_31", "Gold diff @31"],
      ["cs_diff_at_31", "CS diff @31"],
      ["level_diff_at_31", "Level diff @31"],
    ],
  },
  {
    title: "Lane pressure 0–15m",
    fields: [
      ["ally_jg_top_presence_15_pct", "Ally JG top presence %"],
      ["ally_jg_mid_presence_15_pct", "Ally JG mid presence %"],
      ["ally_jg_bot_presence_15_pct", "Ally JG bot presence %"],
      ["enemy_jg_top_presence_15_pct", "Enemy JG top presence %"],
      ["enemy_jg_mid_presence_15_pct", "Enemy JG mid presence %"],
      ["enemy_jg_bot_presence_15_pct", "Enemy JG bot presence %"],
      ["ally_sup_top_presence_15_pct", "Ally SUP top presence %"],
      ["ally_sup_mid_presence_15_pct", "Ally SUP mid presence %"],
      ["ally_sup_bot_presence_15_pct", "Ally SUP bot presence %"],
      ["enemy_sup_top_presence_15_pct", "Enemy SUP top presence %"],
      ["enemy_sup_mid_presence_15_pct", "Enemy SUP mid presence %"],
      ["enemy_sup_bot_presence_15_pct", "Enemy SUP bot presence %"],
      ["ally_jg_my_lane_presence_15_pct", "Ally JG my lane presence %"],
      ["enemy_jg_my_lane_presence_15_pct", "Enemy JG my lane presence %"],
      ["ally_sup_my_lane_presence_15_pct", "Ally SUP my lane presence %"],
      ["enemy_sup_my_lane_presence_15_pct", "Enemy SUP my lane presence %"],
      ["my_lane_support_balance_15_pct", "My lane support balance %"],
      ["ally_jg_my_lane_kp_15", "Ally JG my lane KP @15"],
      ["enemy_jg_my_lane_kp_15", "Enemy JG my lane KP @15"],
      ["ally_sup_my_lane_kp_15", "Ally SUP my lane KP @15"],
      ["enemy_sup_my_lane_kp_15", "Enemy SUP my lane KP @15"],
      ["sup_roam_presence_15_pct", "SUP roam presence %"],
      ["sup_mid_top_presence_15_pct", "SUP mid+top presence %"],
      ["jg_lane_pressure_15_pct", "JG lane pressure %"],
    ],
  },
  {
    title: "Early tempo & mechanics",
    fields: [
      ["had_afk_teammate", "Had AFK teammate (4v5)"],
      ["lane_minions_first_10m", "Lane minions first 10m"],
      ["jungle_cs_first_10m", "Jungle CS first 10m"],
      ["enemy_jg_monsters_stolen", "Enemy JG monsters stolen"],
      ["scuttle_crab_kills", "Scuttle crab kills"],
      ["max_cs_adv_lane_opp", "Max CS adv vs lane opp"],
      ["max_lvl_lead_lane_opp", "Max level lead vs lane opp"],
      ["early_laning_adv", "Early laning gold/exp adv"],
      ["laning_adv", "Laning phase gold/exp adv"],
      ["effective_heal_and_shielding", "Effective heal & shielding"],
      ["save_ally_from_death", "Save ally from death"],
      ["immobilize_and_kill_with_ally", "Immobilize & kill with ally"],
      ["control_ward_river_enemy_half_pct", "Control ward river/enemy half %"],
      ["vision_score_adv_lane_opp", "Vision score adv vs lane opp"],
      ["dodge_skillshots_small_window", "Dodge skillshots (small window)"],
      ["land_skillshots_early", "Land skillshots early"],
      ["outnumbered_kills", "Outnumbered kills"],
      ["kills_on_laners_early_jg", "Kills on laners early (JG)"],
      ["kills_on_other_lanes_early", "Kills on other lanes early"],
      ["epic_monster_steals", "Epic monster steals"],
    ],
  },
  {
    title: "Death cost, resets & macro",
    fields: [
      ["dead_time_seconds", "Dead time (sec)"],
      ["dead_time_pct", "Dead time %"],
      ["opp_cs_during_my_deaths", "Opp CS during my deaths"],
      ["opp_gold_during_my_deaths", "Opp gold during my deaths"],
      ["hoarding_1400g_minutes_pct", "Hoarding 1400g minutes %"],
      ["recalls_estimated_count", "Recalls estimated"],
      ["first_dragon_presence", "First dragon presence"],
      ["first_voidgrubs_presence", "First voidgrubs presence"],
      ["enemy_half_presence_after_15_pct", "Enemy half presence 15m+ %"],
      ["avg_dist_to_nearest_ally_after_15", "Avg dist to nearest ally 15m+"],
    ],
  },
  {
    title: "Runes & spells",
    fields: [
      ["primary_rune", "Primary rune"],
      ["summoner_spells", "Summoner spells"],
    ],
  },
  {
    title: "Session",
    fields: [
      ["game_number_in_session", "Game number in session"],
      ["minutes_since_last_game", "Minutes since last game"],
      ["duration_seconds", "Duration"],
      ["match_date_utc", "Date (UTC)"],
      ["match_date_local", "Date (local)"],
      ["match_id", "Match ID"],
    ],
  },
];

const DETAIL_LABELS = new Map();
for (const group of DETAIL_GROUPS) {
  for (const [key, label] of group.fields) DETAIL_LABELS.set(key, label);
}

// Export columns intentionally not rendered in "Other stats": duplicate/header
// values, raw inventory ids, lineups and service fields. Keep in sync with
// match_core.schema.UI_DETAIL_HIDDEN_COLUMNS (tests/test_ui_schema_sync.py).
const DETAIL_HIDDEN_COLUMNS = new Set([
  "champion",
  "win",
  "duration_formatted",
  "game_start_timestamp",
  "queue_id",
  "summoner_spell_1",
  "summoner_spell_2",
  "item0",
  "item1",
  "item2",
  "item3",
  "item4",
  "item5",
  "item6",
  "item7",
  "my_team",
  "enemy_team",
]);

const ALL_STATS_EXCLUDE = new Set([
  "match_id",
  "game_start_timestamp",
  "queue_id",
  "trinket",
  "win",
  "kda",
  "score",
  "cspm",
  "gpm",
  "kill_participation_pct",
  "damage_to_champions",
  "cpi_reason",
  // Derived dashboard-only fields (already shown elsewhere/not stat cards).
  "date_key",
  "date_label",
  "match_time_local",
  "result",
  "queue_short",
  ...Array.from({ length: 8 }, (_, i) => `item${i}`),
]);

const STAT_LABEL_OVERRIDES = {
  reached_31m: "Reached 31m",
  item_1_time_diff_vs_opp_sec: "Item 1 diff (sec)",
  total_cc_dealt_sec: "CC dealt (sec)",
  cpi_laning: "CPI Laning",
  cpi_economy: "CPI Economy",
  cpi_combat: "CPI Combat",
  cpi_discipline: "CPI Discipline",
  cpi_objectives: "CPI Objectives",
  cpi_dgr: "CPI DGR",
  cpi_weak_link_pen: "CPI weak link",
  cpi_team_context: "CPI team context",
  cpi_bounty_adj: "CPI bounty / clutch",
};

const state = {
  datasets: [],
  dataset: null,
  matches: [],
  filtered: [],
  meta: {},
  columns: [],
  datasetMeta: null,
  paramsAccount: null,
  filters: [],
  filterMode: "all",
  sorts: [{ field: "game_start_timestamp", dir: "desc" }],
  quick: { queue: "all", champion: null, role: null, opponent: null },
  search: "",
  lastN: 0,
  hideAfk: false,
  selected: new Set(),
  expanded: new Set(),
  visibleCount: 80,
  chart: "winrate",
  chartWindow: 10,
  chartSpan: 80,
  chartCpi: "score",
  chartTelemetry: "lane_balance",
  statsTab: "champions",
  statsSort: { field: "total", dir: "desc" },
  mainChart: null,
  sideChart: null,
  championChart: null,
  championPage: {
    open: false,
    champion: null,
    rowFilter: null,
    period: "all",
    start: null,
    end: null,
    sort: { field: "total", dir: "desc" },
    search: "",
    chart: "winrate",
    allStats: false,
    csvMode: "all",
    selected: new Set(),
    visibleKeys: [],
    allGroupCount: 0,
  },
  exportJob: null,
  exportTimer: null,
  palette: { name: "violet", custom: "#a06bff" },
  downloadFormat: "csv",
  searchTimer: null,
};

let championSearchTimer = null;

/* ---------- Formatting helpers ---------- */

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  }[c]));
}

function toNum(value) {
  if (value === null || value === undefined || value === "") return null;
  const n = Number(value);
  return Number.isFinite(n) ? n : null;
}

function fmt(value, digits = 0) {
  const n = toNum(value);
  if (n === null) return "—";
  return n.toLocaleString("en-US", {
    maximumFractionDigits: digits,
    minimumFractionDigits: 0,
  });
}

function fmtSigned(value, digits = 0) {
  const n = toNum(value);
  if (n === null) return "—";
  const s = fmt(Math.abs(n), digits);
  return n > 0 ? `+${s}` : n < 0 ? `-${s}` : s;
}

function fmtPct(value, digits = 0) {
  const n = toNum(value);
  return n === null ? "—" : `${fmt(n, digits)}%`;
}

function fmtDuration(seconds) {
  const n = toNum(seconds);
  if (n === null) return "—";
  const s = Math.max(0, Math.round(n));
  return `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
}

function avg(values) {
  const arr = values.map(toNum).filter((v) => v !== null);
  if (!arr.length) return null;
  return arr.reduce((a, b) => a + b, 0) / arr.length;
}

function sum(values) {
  return values.map(toNum).filter((v) => v !== null).reduce((a, b) => a + b, 0);
}

function shortDate(ts) {
  const d = new Date(ts);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleDateString("en-US", { month: "short", day: "2-digit" });
}

function weekday(ts) {
  const d = new Date(ts);
  return Number.isNaN(d.getTime())
    ? ""
    : d.toLocaleDateString("en-US", { weekday: "short" });
}

function formatTime(ts) {
  const d = new Date(ts);
  return Number.isNaN(d.getTime())
    ? "—"
    : d.toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit" });
}

function formatDateTime(ts) {
  const d = new Date(ts);
  return Number.isNaN(d.getTime()) ? "—" : d.toLocaleString();
}

function scoreColor(score) {
  const n = toNum(score);
  if (n === null) return "var(--muted-2)";
  if (n >= 70) return "var(--accent)";
  if (n >= 55) return "var(--green)";
  if (n >= 40) return "var(--gold)";
  return "var(--loss)";
}

function kdaColor(kda) {
  const value = Math.max(0, Math.min(6, toNum(kda) ?? 0));
  const hue = (value / 6) * 140;
  return `hsl(${hue.toFixed(0)}, 78%, 62%)`;
}

function pctColor(value) {
  const n = Math.max(0, Math.min(100, toNum(value) ?? 0));
  const stops = [
    [0, "#f0525d"],
    [45, "#f0b84a"],
    [75, "#7bd88f"],
    [100, "#35d07f"],
  ];
  for (let i = 0; i < stops.length - 1; i += 1) {
    const [p0, c0] = stops[i];
    const [p1, c1] = stops[i + 1];
    if (n <= p1) {
      const t = (n - p0) / (p1 - p0);
      return mixHex(c0, c1, t);
    }
  }
  return stops[stops.length - 1][1];
}

const PALETTES = {
  violet: {
    label: "Violet",
    accent: "#a06bff",
    strong: "#c084fc",
    win: "#8b5cf6",
  },
  blue: {
    label: "Blue",
    accent: "#4c9aff",
    strong: "#7cc0ff",
    win: "#3f8cff",
  },
  emerald: {
    label: "Emerald",
    accent: "#35d07f",
    strong: "#6ee7a8",
    win: "#22c55e",
  },
  amber: {
    label: "Amber",
    accent: "#f0b84a",
    strong: "#fcd34d",
    win: "#f59e0b",
  },
  rose: {
    label: "Rose",
    accent: "#f472b6",
    strong: "#fb7fc1",
    win: "#ec4899",
  },
};

function cssVar(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

function hexToRgb(hex) {
  let value = String(hex || "").trim().replace("#", "");
  if (value.length === 3) {
    value = value.split("").map((c) => c + c).join("");
  }
  if (!/^[0-9a-fA-F]{6}$/.test(value)) return [160, 107, 255];
  return [
    parseInt(value.slice(0, 2), 16),
    parseInt(value.slice(2, 4), 16),
    parseInt(value.slice(4, 6), 16),
  ];
}

function rgbToHex(rgb) {
  return `#${rgb.map((v) => Math.max(0, Math.min(255, Math.round(v))).toString(16).padStart(2, "0")).join("")}`;
}

function mixHex(hex, target, amount) {
  const a = hexToRgb(hex);
  const b = hexToRgb(target);
  return rgbToHex(a.map((v, i) => v + (b[i] - v) * amount));
}

function hexToRgba(hex, alpha) {
  const [r, g, b] = hexToRgb(hex);
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

function applyPalette(name, customColor = "#a06bff", silent = false) {
  const root = document.documentElement;
  const props = [
    "--accent",
    "--accent-2",
    "--accent-soft",
    "--accent-text",
    "--accent-strong",
    "--purple",
    "--win",
    "--win-soft",
    "--win-text",
    "--loss",
    "--loss-soft",
  ];
  root.dataset.theme = name;
  for (const prop of props) root.style.removeProperty(prop);

  if (name === "custom") {
    const color = customColor || "#a06bff";
    root.style.setProperty("--accent", color);
    root.style.setProperty("--accent-2", mixHex(color, "#000000", 0.22));
    root.style.setProperty("--accent-soft", hexToRgba(color, 0.14));
    root.style.setProperty("--accent-text", mixHex(color, "#ffffff", 0.55));
    root.style.setProperty("--accent-strong", mixHex(color, "#ffffff", 0.25));
    root.style.setProperty("--purple", mixHex(color, "#ffffff", 0.25));
    const winColor = mixHex("#22c55e", color, 0.12);
    const lossColor = mixHex("#ef4444", color, 0.08);
    root.style.setProperty("--win", winColor);
    root.style.setProperty("--win-soft", hexToRgba(winColor, 0.14));
    root.style.setProperty("--win-text", mixHex(winColor, "#ffffff", 0.6));
    root.style.setProperty("--loss", lossColor);
    root.style.setProperty("--loss-soft", hexToRgba(lossColor, 0.14));
  }

  state.palette = {
    name,
    custom: name === "custom" ? customColor : state.palette.custom,
  };
  try {
    localStorage.setItem(
      "lol-dashboard-palette",
      JSON.stringify(state.palette)
    );
  } catch {
    /* ignore */
  }

  if (!silent) {
    if (state.matches.length) renderAll();
    if (state.championPage.open) renderChampionPage();
    renderPaletteOptions();
  }
}

function renderPaletteOptions() {
  const options = Object.entries(PALETTES)
    .map(
      ([key, palette]) => `
      <button class="palette-option ${state.palette.name === key ? "active" : ""}" data-palette="${key}">
        <span class="palette-preview">
          <span style="background:${palette.accent}"></span>
          <span style="background:${palette.win}"></span>
          <span style="background:${palette.strong}"></span>
        </span>
        ${palette.label}
      </button>
    `
    )
    .join("");
  const custom = `
    <button class="palette-option ${state.palette.name === "custom" ? "active" : ""}" data-palette="custom">
      <span class="palette-preview">
        <span style="background:${state.palette.custom}"></span>
        <span style="background:${mixHex(state.palette.custom, "#ffffff", 0.3)}"></span>
        <span style="background:${mixHex(state.palette.custom, "#000000", 0.25)}"></span>
      </span>
      Custom
    </button>
  `;
  $("#paletteOptions").innerHTML = options + custom;
}

function openPaletteModal() {
  renderPaletteOptions();
  $("#customAccent").value = state.palette.custom;
  $("#paletteModal").classList.remove("hidden");
}

function initPalette() {
  let saved = null;
  try {
    saved = JSON.parse(localStorage.getItem("lol-dashboard-palette"));
  } catch {
    saved = null;
  }
  if (saved && (saved.name in PALETTES || saved.name === "custom")) {
    applyPalette(saved.name, saved.custom || "#a06bff", true);
  } else {
    applyPalette("violet", "#a06bff", true);
  }
}

function championIcon(name) {
  if (!name) return PLACEHOLDER;
  return state.meta.champions?.[name]?.icon || PLACEHOLDER;
}

function itemInfo(id) {
  return state.meta.items?.[String(id)] || null;
}

function itemIcon(id, extraClass = "") {
  const info = itemInfo(id);
  return `<img class="${extraClass}" src="${info?.icon || PLACEHOLDER}" title="${esc(info?.name || `Item ${id}`)}" alt="">`;
}

function spellIcon(name, extraClass = "") {
  const info = state.meta.spells?.[name];
  return info
    ? `<img${extraClass ? ` class="${extraClass}"` : ""} src="${info.icon}" title="${esc(name)}" alt="">`
    : "";
}

function runeIcon(name) {
  const info = state.meta.runes?.[name];
  return info
    ? `<img src="${info.icon}" title="${esc(name)}" alt="">`
    : "";
}

function roleLabel(role) {
  return ROLE_LABELS[role] || role || "Unknown";
}

function roleShort(role) {
  return ROLE_SHORT[role] || "UNK";
}

/* ---------- Aggregation ---------- */

function aggregate(rows) {
  const total = rows.length;
  const wins = rows.filter((m) => m.win).length;
  const losses = total - wins;
  const winrate = total ? (wins / total) * 100 : 0;
  const kda = avg(rows.map((m) => m.kda));
  const kp = avg(rows.map((m) => m.kill_participation_pct));
  const cspm = avg(rows.map((m) => m.cspm));
  const gpm = avg(rows.map((m) => m.gpm));
  const damage = avg(rows.map((m) => m.damage_to_champions));
  const vision = avg(rows.map((m) => m.vision_score));
  const vspm = avg(
    rows.map((m) => {
      const duration = toNum(m.duration_seconds);
      const score = toNum(m.vision_score);
      return duration && score !== null ? score / (duration / 60) : null;
    })
  );
  const score = avg(rows.map((m) => m.score));
  const duration = avg(rows.map((m) => m.duration_seconds));
  const form = rows.slice(0, 10).map((m) => (m.win ? "W" : "L"));
  let streak = 0;
  let streakType = null;
  for (const m of rows) {
    const t = m.win ? "W" : "L";
    if (streakType === null) {
      streakType = t;
      streak = 1;
    } else if (t === streakType) {
      streak += 1;
    } else {
      break;
    }
  }
  return {
    total,
    wins,
    losses,
    winrate,
    kda,
    kp,
    cspm,
    gpm,
    damage,
    vision,
    vspm,
    score,
    duration,
    form,
    streak,
    streakType,
  };
}

function groupBy(rows, keyFn) {
  const map = new Map();
  for (const row of rows) {
    const key = keyFn(row);
    if (key === null || key === undefined || key === "") continue;
    if (!map.has(key)) map.set(key, []);
    map.get(key).push(row);
  }
  return Array.from(map.entries()).map(([key, items]) => ({
    key,
    rows: items,
    agg: aggregate(items),
  }));
}

/* ---------- Filtering & sorting ---------- */

function matchQuick(m) {
  if (state.quick.queue !== "all" && m.queue_short !== state.quick.queue) return false;
  if (state.quick.champion && m.champion !== state.quick.champion) return false;
  if (state.quick.role && m.position !== state.quick.role) return false;
  if (state.quick.opponent && m.lane_opponent !== state.quick.opponent) return false;
  return true;
}

function matchSearch(m) {
  if (!state.search) return true;
  const q = state.search.toLowerCase();
  return [
    m.champion,
    m.lane_opponent,
    m.match_id,
    m.my_team,
    m.enemy_team,
    m.queue_short,
    m.queue_name,
    m.patch,
  ]
    .filter(Boolean)
    .some((v) => String(v).toLowerCase().includes(q));
}

function evalFilter(m, f) {
  const raw = m[f.field];
  const op = f.op;
  const target = f.value;

  if (target === "" || target === null || target === undefined) return true;

  if (f.field === "date_key") {
    const a = String(raw || "");
    const b = String(target);
    if (op === "=") return a === b;
    if (op === "!=") return a !== b;
    if (op === ">") return a > b;
    if (op === ">=") return a >= b;
    if (op === "<") return a < b;
    if (op === "<=") return a <= b;
  }

  const def = FILTER_FIELDS.find((x) => x.key === f.field) || {};
  if (def.type === "number" || def.type === "date") {
    const a = toNum(raw);
    const b = toNum(target);
    if (a === null || b === null) return false;
    if (op === "=") return a === b;
    if (op === "!=") return a !== b;
    if (op === ">") return a > b;
    if (op === ">=") return a >= b;
    if (op === "<") return a < b;
    if (op === "<=") return a <= b;
  }

  if (def.type === "boolean" || f.field === "win") {
    const a = Boolean(raw);
    const b = String(target).toLowerCase() === "true";
    return op === "!=" ? a !== b : a === b;
  }

  const a = String(raw ?? "").toLowerCase();
  const b = String(target ?? "").toLowerCase();
  if (op === "contains") return a.includes(b);
  if (op === "not_contains") return !a.includes(b);
  if (op === "!=") return a !== b;
  if (op === ">") return a > b;
  if (op === ">=") return a >= b;
  if (op === "<") return a < b;
  if (op === "<=") return a <= b;
  return a === b;
}

function matchQuery(m) {
  if (!state.filters.length) return true;
  const results = state.filters.map((f) => evalFilter(m, f));
  return state.filterMode === "any" ? results.some(Boolean) : results.every(Boolean);
}

function compareValues(a, b) {
  const aEmpty = a === null || a === undefined || a === "";
  const bEmpty = b === null || b === undefined || b === "";
  if (aEmpty && bEmpty) return 0;
  if (aEmpty) return 1;
  if (bEmpty) return -1;
  const an = toNum(a);
  const bn = toNum(b);
  if (an !== null && bn !== null) return an - bn;
  return String(a).localeCompare(String(b), "en", { sensitivity: "base" });
}

function compareSortedValues(a, b, dir) {
  const aEmpty = a === null || a === undefined || a === "";
  const bEmpty = b === null || b === undefined || b === "";
  if (aEmpty && bEmpty) return 0;
  // Missing values always go last, regardless of sort direction.
  if (aEmpty) return 1;
  if (bEmpty) return -1;
  const cmp = compareValues(a, b);
  return dir === "asc" ? cmp : -cmp;
}

function compareRows(a, b) {
  for (const s of state.sorts) {
    const cmp = compareSortedValues(a[s.field], b[s.field], s.dir);
    if (cmp !== 0) return cmp;
  }
  return (b.game_start_timestamp || 0) - (a.game_start_timestamp || 0);
}

function getFiltered() {
  let rows = state.matches.filter(
    (m) => matchQuick(m) && matchSearch(m) && matchQuery(m)
  );
  if (state.hideAfk) {
    rows = rows.filter((m) => m.had_afk_teammate !== true);
  }
  rows.sort(compareRows);
  if (state.lastN > 0) rows = rows.slice(0, state.lastN);
  return rows;
}

/* ---------- Rendering: topbar / summary ---------- */

function renderTopbar() {
  const meta = state.datasetMeta || {};
  const account = meta.account || state.paramsAccount || "Unknown";
  $("#pageTitle").textContent = "Match history";
  const parts = [];
  if (account) parts.push(esc(account));
  if (meta.rows) parts.push(`${fmt(meta.rows)} матчей`);
  if (meta.start && meta.end) parts.push(`${esc(meta.start)} — ${esc(meta.end)}`);
  $("#datasetMeta").innerHTML = parts.join(" · ");
  $("#datasetSelect").value = state.dataset || "";
}

function renderSummary(rows) {
  const agg = aggregate(rows);
  const last30 = aggregate(rows.slice(0, 30));
  $("#summary").innerHTML = `
    <div class="summary-card wide">
      <div class="summary-label">Winrate</div>
      <div class="summary-inline">
        <div class="mini-donut" style="--wr:${agg.winrate};--win:${pctColor(agg.winrate)}"><span>${Math.round(agg.winrate)}%</span></div>
        <div>
          <div class="summary-value">${fmt(agg.wins)}<small>W</small> - ${fmt(agg.losses)}<small>L</small></div>
          <div class="summary-sub">${fmt(agg.total)} матчей · ${fmt(agg.streak)} ${agg.streakType === "W" ? "win streak" : agg.streakType === "L" ? "loss streak" : ""}</div>
        </div>
      </div>
    </div>
    <div class="summary-card wide">
      <div class="summary-label">Last 30 games</div>
      <div class="summary-value" style="color:${pctColor(last30.winrate)}">${Math.round(last30.winrate)}% <small>WR</small></div>
      <div class="summary-sub">${fmt(last30.wins)}W - ${fmt(last30.losses)}L · ${fmt(last30.kda, 2)} KDA</div>
    </div>
    <div class="summary-card">
      <div class="summary-label">Avg KDA</div>
      <div class="summary-value">${fmt(agg.kda, 2)}</div>
      <div class="summary-sub"><span style="color:${pctColor(agg.kp)}">${fmtPct(agg.kp, 1)} KP</span></div>
    </div>
    <div class="summary-card">
      <div class="summary-label">Avg CS / min</div>
      <div class="summary-value">${fmt(agg.cspm, 2)}</div>
      <div class="summary-sub">${fmt(agg.gpm, 1)} gold / min</div>
    </div>
    <div class="summary-card">
      <div class="summary-label">Avg CPI <button class="info-btn" data-score-info title="Как считается CPI">?</button></div>
      <div class="summary-value">${fmt(agg.score, 1)}</div>
      <div class="summary-sub">${fmt(agg.damage, 0)} dmg · ${fmt(agg.vision, 1)} vision</div>
    </div>
  `;
}

/* ---------- Rendering: sidebar ---------- */

function avgTruePct(rows, key) {
  const values = rows
    .map((m) => m[key])
    .filter((v) => v === true || v === false);
  if (!values.length) return null;
  return (values.filter((v) => v === true).length / values.length) * 100;
}

function telemetryStat(label, value, title = "") {
  return `
    <div class="telemetry-stat" ${title ? `title="${esc(title)}"` : ""}>
      <span class="telemetry-stat-label">${esc(label)}</span>
      <strong class="telemetry-stat-value">${value}</strong>
    </div>
  `;
}

function telemetryCard(title, subtitle, stats) {
  return `
    <div class="telemetry-card">
      <div class="telemetry-card-head">
        <div>
          <div class="telemetry-card-title">${esc(title)}</div>
          <div class="telemetry-card-sub">${esc(subtitle)}</div>
        </div>
      </div>
      <div class="telemetry-stats">${stats.join("")}</div>
    </div>
  `;
}

function renderTelemetrySummary(rows) {
  const el = $("#telemetrySummary");
  if (!el) return;
  const avgOf = (key) => avg(rows.map((m) => m[key]));
  const pct = (key, digits = 1) => fmtPct(avgOf(key), digits);
  const signedPct = (key, digits = 1) => {
    const value = avgOf(key);
    return value === null ? "—" : `${fmtSigned(value, digits)}%`;
  };
  const num = (key, digits = 1) => fmt(avgOf(key), digits);
  const signedNum = (key, digits = 1) => fmtSigned(avgOf(key), digits);
  const boolPct = (key) => fmtPct(avgTruePct(rows, key), 0);

  const laneStats = [
    telemetryStat("Lane balance", signedPct("my_lane_support_balance_15_pct"), "my_lane_support_balance_15_pct = (ally JG+SUP) − (enemy JG+SUP) на твоей линии"),
    telemetryStat("Ally JG my lane", pct("ally_jg_my_lane_presence_15_pct"), "Доля киллов на твоей линии до 15м с участием союзного лесника"),
    telemetryStat("Ally SUP my lane", pct("ally_sup_my_lane_presence_15_pct"), "Доля киллов на твоей линии до 15м с участием союзного саппорта"),
    telemetryStat("Enemy JG my lane", pct("enemy_jg_my_lane_presence_15_pct"), "Доля киллов на твоей линии до 15м с участием вражеского лесника"),
    telemetryStat("Enemy SUP my lane", pct("enemy_sup_my_lane_presence_15_pct"), "Доля киллов на твоей линии до 15м с участием вражеского саппорта"),
    telemetryStat("SUP roam", pct("sup_roam_presence_15_pct"), "Не-базовые кадры 2–14м вне BOT (для SUPPORT)"),
    telemetryStat("SUP mid+top", pct("sup_mid_top_presence_15_pct"), "Не-базовые кадры 2–14м в MID+TOP (для SUPPORT)"),
    telemetryStat("JG lane pressure", pct("jg_lane_pressure_15_pct"), "Не-базовые кадры 2–14м на TOP+MID+BOT (для JUNGLE)"),
  ];

  const tempoStats = [
    telemetryStat("Lane CS 10m", num("lane_minions_first_10m", 1), "laneMinionsFirst10Minutes"),
    telemetryStat("Jungle CS 10m", num("jungle_cs_first_10m", 1), "jungleCsBefore10Minutes"),
    telemetryStat("Max CS adv", signedNum("max_cs_adv_lane_opp", 1), "maxCsAdvantageOnLaneOpponent"),
    telemetryStat("Max lvl lead", signedNum("max_lvl_lead_lane_opp", 1), "maxLevelLeadLaneOpponent"),
    telemetryStat("Early laning adv", signedNum("early_laning_adv", 1), "earlyLaningPhaseGoldExpAdvantage"),
    telemetryStat("Laning adv", signedNum("laning_adv", 1), "laningPhaseGoldExpAdvantage"),
    telemetryStat("Ward river/enemy", pct("control_ward_river_enemy_half_pct"), "controlWardTimeCoverageInRiverOrEnemyHalf, 0–100%"),
    telemetryStat("Vision adv", num("vision_score_adv_lane_opp", 2), "visionScoreAdvantageLaneOpponent"),
    telemetryStat("Dodge skillshots", num("dodge_skillshots_small_window", 1), "dodgeSkillShotsSmallWindow"),
    telemetryStat("Land skillshots", num("land_skillshots_early", 1), "landSkillShotsEarlyGame"),
    telemetryStat("Heal & shield", num("effective_heal_and_shielding", 0), "effectiveHealAndShielding"),
    telemetryStat("Save ally", num("save_ally_from_death", 1), "saveAllyFromDeath"),
    telemetryStat("Immobilize+kill", num("immobilize_and_kill_with_ally", 1), "immobilizeAndKillWithAlly"),
    telemetryStat("Outnumbered kills", num("outnumbered_kills", 1), "outnumberedKills"),
    telemetryStat("JG early lane kills", num("kills_on_laners_early_jg", 1), "killsOnLanersEarlyJungleAsJungler"),
    telemetryStat("Other lane kills", num("kills_on_other_lanes_early", 1), "killsOnOtherLanesEarlyJungleAsLaner"),
    telemetryStat("Epic steals", num("epic_monster_steals", 1), "epicMonsterSteals"),
    telemetryStat("Scuttles", num("scuttle_crab_kills", 1), "scuttleCrabKills"),
    telemetryStat("Enemy JG stolen", num("enemy_jg_monsters_stolen", 1), "enemyJungleMonsterKills"),
    telemetryStat("AFK teammate", boolPct("had_afk_teammate"), "Доля матчей с hadAfkTeammate = True"),
  ];

  const macroStats = [
    telemetryStat("Dead time", pct("dead_time_pct"), "dead_time_pct = totalTimeSpentDead / duration"),
    telemetryStat("Dead seconds", num("dead_time_seconds", 0), "totalTimeSpentDead"),
    telemetryStat("Opp CS on deaths", num("opp_cs_during_my_deaths", 1), "Прирост CS оппонента на минутных интервалах твоих смертей"),
    telemetryStat("Opp gold on deaths", num("opp_gold_during_my_deaths", 0), "Прирост золота оппонента на минутных интервалах твоих смертей"),
    telemetryStat("Hoarding 1400g", pct("hoarding_1400g_minutes_pct"), "Доля кадров 5–25м с currentGold ≥ 1400"),
    telemetryStat("Recalls", num("recalls_estimated_count", 1), "Оценка бэков: кадры в базе + кластеры покупок (разрыв ≥45с)"),
    telemetryStat("First dragon", boolPct("first_dragon_presence"), "Участие в первом убийстве дракона"),
    telemetryStat("First voidgrubs", boolPct("first_voidgrubs_presence"), "Участие в первом кемпе личинок"),
    telemetryStat("Enemy half 15m+", pct("enemy_half_presence_after_15_pct"), "Доля не-базовых кадров после 15:00 на вражеской половине"),
    telemetryStat("Dist to ally 15m+", num("avg_dist_to_nearest_ally_after_15", 0), "Средняя дистанция до ближайшего союзника вне базы после 15:00"),
  ];

  el.innerHTML = `
    <div class="telemetry-head">
      <div>
        <div class="telemetry-head-title">Telemetry overview</div>
        <div class="telemetry-head-sub">Давление 0–15м · ранний темп и механика · цена смертей и макро</div>
      </div>
      <button class="info-btn" data-telemetry-info title="Как читать телеметрию">?</button>
    </div>
    ${telemetryCard("Давление на линиях 0–15м", "Саппорт и лесник: присутствие по линиям, событийные KP и роумы", laneStats)}
    ${telemetryCard("Ранний темп и механика (10м / Challenges)", "10-минутный CS, перевес над оппонентом, варды, скиллшоты, сейвы", tempoStats)}
    ${telemetryCard("Цена смертей, ресеты и макро", "Время в смерти, прирост оппонента, хординг, бэки, объекты и половина карты", macroStats)}
  `;
}

let sidebarFormOutcomes = [];
let sidebarFormWidth = 0;

function renderFormPills(outcomes) {
  const el = $("#formPills");
  if (!el) return;
  if (!outcomes.length) {
    el.innerHTML = '<span class="muted">no games</span>';
    return;
  }
  const styles = getComputedStyle(el);
  const gap = parseFloat(styles.columnGap) || parseFloat(styles.gap) || 4;
  const width = el.clientWidth;
  sidebarFormWidth = width;
  const perRow = Math.max(1, Math.floor((width + gap) / (20 + gap)));
  const count = Math.min(outcomes.length, perRow * 2);
  el.innerHTML = outcomes
    .slice(0, count)
    .map(
      (f, i) =>
        `<span class="form-pill ${f === "W" ? "w" : "l"}" title="Матч ${i + 1} (свежие сверху)">${f}</span>`
    )
    .join("");
}

function renderSidebar() {
  const all = state.matches.slice().sort((a, b) => b.game_start_timestamp - a.game_start_timestamp);
  const agg = aggregate(all);
  const meta = state.datasetMeta || {};
  const account = meta.account || state.paramsAccount || "Unknown";
  const [name, tag] = account.includes("#") ? account.split("#") : [account, ""];

  const champGroups = groupBy(all, (m) => m.champion).sort(
    (a, b) => b.agg.total - a.agg.total
  );
  const topChamp = champGroups[0]?.key;
  const avatar = topChamp ? championIcon(topChamp) : PLACEHOLDER;
  const region = meta.region || "—";
  const queueLabel =
    all.length && all.every((m) => m.queue_short === "Solo/Duo")
      ? "Ranked Solo"
      : all.length && all.every((m) => m.queue_short === "Flex")
        ? "Ranked Flex"
        : "All queues";

  $("#profileCard").innerHTML = `
    <img class="profile-avatar" src="${avatar}" alt="">
    <div style="min-width:0">
      <div class="profile-name" title="${esc(account)}">${esc(name || "Unknown")}</div>
      <div class="profile-tag">${tag ? `#${esc(tag)}` : "CSV dataset"}</div>
      <div class="profile-badges">
        <span class="pill blue">${esc(region)}</span>
        <span class="pill">${fmt(meta.rows || all.length)} games</span>
        <span class="pill">CSV</span>
      </div>
    </div>
  `;

  sidebarFormOutcomes = all.map((m) => (m.win ? "W" : "L"));

  $("#rankCard").innerHTML = `
    <div class="rank-head">
      <span class="rank-label">${esc(queueLabel)}</span>
      <span class="rank-record">${fmt(agg.wins)}W - ${fmt(agg.losses)}L (${fmt(agg.winrate, 0)}%)</span>
    </div>
    <div class="rank-main">
      <div class="winrate-donut" style="--wr:${agg.winrate};--win:${pctColor(agg.winrate)}">
        <div class="winrate-donut-inner">
          <div class="winrate-donut-value">${Math.round(agg.winrate)}%</div>
          <div class="winrate-donut-label">Winrate</div>
        </div>
      </div>
      <div class="rank-stats">
        <div class="rank-stat-row"><span>KDA</span><strong>${fmt(agg.kda, 2)}</strong></div>
        <div class="rank-stat-row"><span>KP</span><strong>${fmtPct(agg.kp, 1)}</strong></div>
        <div class="rank-stat-row"><span>CS / min</span><strong>${fmt(agg.cspm, 2)}</strong></div>
        <div class="rank-stat-row"><span>Avg score</span><strong>${fmt(agg.score, 0)}</strong></div>
        <div class="rank-stat-row"><span>Streak</span><strong>${fmt(agg.streak)} ${agg.streakType || ""}</strong></div>
      </div>
    </div>
    <div class="form-pills" id="formPills"></div>
    <div class="side-chart-head">
      <span class="side-chart-title"><i class="side-chart-dot"></i>Winrate trend</span>
      <span class="side-chart-sub">rolling 10 · last ${Math.min(30, all.length)} games</span>
    </div>
    <div class="side-chart-wrap"><canvas id="sideChart"></canvas></div>
  `;
  renderFormPills(sidebarFormOutcomes);

  $("#championPerformance").innerHTML =
    champGroups
      .slice(0, 6)
      .map((g) => {
        const active = state.quick.champion === g.key ? "active" : "";
        return `
          <div class="side-row ${active}" data-champion="${esc(g.key)}">
            <img src="${championIcon(g.key)}" alt="">
            <div style="min-width:0">
              <div class="side-row-name champion-link" data-open-champion="${esc(g.key)}" title="Открыть статистику чемпиона">${esc(g.key)}</div>
              <div class="side-row-sub">${fmt(g.agg.total)} games · ${fmtPct(g.agg.winrate, 0)} WR</div>
            </div>
            <div class="side-row-right">
              <strong style="color:${kdaColor(g.agg.kda)}">${fmt(g.agg.kda, 2)}</strong>
              <span>${fmt(g.agg.cspm, 1)} CS/M</span>
            </div>
          </div>
        `;
      })
      .join("") || '<div class="muted" style="padding:6px">No champion data</div>';

  const roleGroups = groupBy(all, (m) => m.position || "UNKNOWN");
  roleGroups.sort((a, b) => {
    const ia = ROLE_ORDER.indexOf(a.key);
    const ib = ROLE_ORDER.indexOf(b.key);
    return (ia === -1 ? 99 : ia) - (ib === -1 ? 99 : ib);
  });
  $("#rolePerformance").innerHTML =
    roleGroups
      .map((g) => {
        const active = state.quick.role === g.key ? "active" : "";
        return `
          <div class="side-row role-row ${active}" data-role="${esc(g.key)}">
            <div style="min-width:0">
              <div class="side-row-name">${esc(roleLabel(g.key))}</div>
              <div class="side-row-sub">${fmt(g.agg.total)} games · ${fmtPct(g.agg.winrate, 0)} WR</div>
            </div>
            <div class="role-stats">
              <div><strong style="color:${kdaColor(g.agg.kda)}">${fmt(g.agg.kda, 2)}</strong><span>KDA</span></div>
              <div><strong>${fmt(g.agg.cspm, 1)}</strong><span>CS/M</span></div>
              <div><strong>${fmt(g.agg.vspm, 2)}</strong><span>Vis/M</span></div>
            </div>
          </div>
        `;
      })
      .join("") || '<div class="muted" style="padding:6px">No role data</div>';

  renderSideChart(all.slice(0, 30).reverse());
}

function renderSideChart(rowsAsc) {
  if (!window.Chart) return;
  const canvas = $("#sideChart");
  if (!canvas) return;
  if (state.sideChart) {
    state.sideChart.destroy();
    state.sideChart = null;
  }
  const hot = Math.min(30, rowsAsc.length);
  const windowSize = Math.min(10, Math.max(1, hot));
  const values = rollingAvg(rowsAsc.map((m) => (m.win ? 100 : 0)), windowSize);
  const labels = rowsAsc.map((m) => shortDate(m.game_start_timestamp));
  const ctx = canvas.getContext("2d");
  const accent = cssVar("--accent") || "#a06bff";
  const gradient = ctx.createLinearGradient(0, 0, 0, 92);
  gradient.addColorStop(0, hexToRgba(accent, 0.35));
  gradient.addColorStop(1, hexToRgba(accent, 0));

  state.sideChart = new Chart(ctx, {
    type: "line",
    data: {
      labels,
      datasets: [
        {
          label: `Winrate (rolling ${windowSize})`,
          data: values,
          borderColor: accent,
          backgroundColor: gradient,
          fill: true,
          borderWidth: 2,
          pointRadius: 0,
          pointHoverRadius: 3,
          tension: 0.35,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      interaction: { mode: "index", intersect: false },
      plugins: {
        legend: { display: false },
        tooltip: {
          backgroundColor: "#111923",
          borderColor: "#2b3a4e",
          borderWidth: 1,
          titleColor: "#e8eef7",
          bodyColor: "#c8d3e2",
          padding: 8,
          displayColors: false,
          callbacks: {
            title: (items) => labels[items[0]?.dataIndex] || "",
            label: (item) =>
              `Winrate (${windowSize}): ${fmt(item.parsed.y, 0)}%`,
          },
        },
      },
      scales: {
        x: {
          display: true,
          grid: { display: false },
          border: { display: false },
          ticks: {
            color: "#637086",
            font: { size: 9 },
            maxTicksLimit: 3,
            maxRotation: 0,
            autoSkip: true,
          },
        },
        y: {
          display: true,
          position: "right",
          min: 0,
          max: 100,
          grid: { color: "rgba(36,48,65,0.45)", drawTicks: false },
          border: { display: false },
          ticks: {
            color: "#637086",
            font: { size: 9 },
            stepSize: 50,
            padding: 4,
            callback: (value) => `${value}%`,
          },
        },
      },
      elements: { line: { capBezierPoints: true } },
    },
  });
}

/* ---------- Rendering: charts ---------- */

const CPI_METRICS = [
  ["score", "Score", "score", "accent"],
  ["laning", "Laning", "cpi_laning", "purple"],
  ["economy", "Economy", "cpi_economy", "green"],
  ["combat", "Combat", "cpi_combat", "gold"],
  ["discipline", "Discipline", "cpi_discipline", "red"],
  ["objectives", "Objectives", "cpi_objectives", "blue"],
];

const TELEMETRY_METRICS = [
  ["lane_balance", "Lane balance", "my_lane_support_balance_15_pct", "accent", "%", 1, -100, 100],
  ["sup_roam", "SUP roam", "sup_roam_presence_15_pct", "purple", "%", 1, 0, 100],
  ["jg_pressure", "JG pressure", "jg_lane_pressure_15_pct", "green", "%", 1, 0, 100],
  ["dead_time", "Dead time", "dead_time_pct", "red", "%", 1, 0, 100],
  ["ward_cov", "Ward river/enemy", "control_ward_river_enemy_half_pct", "blue", "%", 1, 0, 100],
  ["hoarding", "Hoarding 1400g", "hoarding_1400g_minutes_pct", "gold", "%", 1, 0, 100],
  ["enemy_half", "Enemy half 15m+", "enemy_half_presence_after_15_pct", "accent", "%", 1, 0, 100],
  ["ally_dist", "Dist to ally 15m+", "avg_dist_to_nearest_ally_after_15", "purple", "", 0, undefined, undefined],
  ["recalls", "Recalls", "recalls_estimated_count", "green", "", 1, 0, undefined],
];

function renderChartTabs() {
  const tabs = [
    ["winrate", "Winrate"],
    ["kda", "KDA"],
    ["cspm", "CS / min"],
    ["damage", "Damage"],
    ["cpi", "CPI"],
    ["telemetry", "Telemetry"],
    ["champions", "Champions"],
    ["roles", "Roles"],
  ];
  $("#chartTabs").innerHTML = tabs
    .map(
      ([key, label]) =>
        `<button class="tab ${state.chart === key ? "active" : ""}" data-chart="${key}">${label}</button>`
    )
    .join("");

  const cpiTabs = $("#chartCpiTabs");
  if (cpiTabs) {
    cpiTabs.classList.toggle("hidden", state.chart !== "cpi");
    if (state.chart === "cpi") {
      cpiTabs.innerHTML = CPI_METRICS.map(
        ([key, label]) =>
          `<button class="tab ${state.chartCpi === key ? "active" : ""}" data-cpi="${key}" title="CPI ${label}">${label}</button>`
      ).join("");
    }
  }

  const telemetryTabs = $("#chartTelemetryTabs");
  if (telemetryTabs) {
    telemetryTabs.classList.toggle("hidden", state.chart !== "telemetry");
    if (state.chart === "telemetry") {
      telemetryTabs.innerHTML = TELEMETRY_METRICS.map(
        ([key, label]) =>
          `<button class="tab ${state.chartTelemetry === key ? "active" : ""}" data-telemetry="${key}" title="${esc(label)}">${esc(label)}</button>`
      ).join("");
    }
  }

  const winSelect = $("#chartWindow");
  const spanSelect = $("#chartSpan");
  const categorical = state.chart === "champions" || state.chart === "roles";
  if (winSelect) {
    winSelect.value = String(state.chartWindow);
    winSelect.disabled = categorical;
  }
  if (spanSelect) {
    spanSelect.value = String(state.chartSpan);
    spanSelect.disabled = categorical;
  }
}

function rollingAvg(values, windowSize, skipNull = false) {
  const out = [];
  const win = [];
  let acc = 0;
  let count = 0;
  for (let i = 0; i < values.length; i += 1) {
    const raw = skipNull ? toNum(values[i]) : (toNum(values[i]) ?? 0);
    win.push(raw);
    if (raw !== null) {
      acc += raw;
      count += 1;
    }
    if (win.length > windowSize) {
      const old = win.shift();
      if (old !== null) {
        acc -= old;
        count -= 1;
      }
    }
    out.push(count ? acc / count : null);
  }
  return out;
}

function renderCharts(rows) {
  renderChartTabs();
  if (!window.Chart) {
    $("#chartSub").textContent = "Chart.js не загрузился";
    return;
  }
  if (state.mainChart) {
    state.mainChart.destroy();
    state.mainChart = null;
  }
  const canvas = $("#mainChart");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  const theme = {
    accent: cssVar("--accent") || "#a06bff",
    purple: cssVar("--purple") || "#c084fc",
    green: cssVar("--green") || "#35d07f",
    gold: cssVar("--gold") || "#f0b84a",
    red: cssVar("--loss") || "#f0525d",
    blue: cssVar("--accent-2") || "#7c4dff",
  };

  if (state.chart === "champions" || state.chart === "roles") {
    const isChamp = state.chart === "champions";
    const groups = groupBy(rows, (m) => (isChamp ? m.champion : m.position || "UNKNOWN"))
      .sort((a, b) => b.agg.total - a.agg.total)
      .slice(0, 10);
    const labels = groups.map((g) => (isChamp ? g.key : roleLabel(g.key)));
    const games = groups.map((g) => g.agg.total);
    const winrate = groups.map((g) => Number(g.agg.winrate.toFixed(1)));
    $("#chartSub").textContent = isChamp
      ? "Топ-10 чемпионов по количеству игр"
      : "Игры и winrate по ролям";
    state.mainChart = new Chart(ctx, {
      type: "bar",
      data: {
        labels,
        datasets: [
          {
            type: "bar",
            label: "Games",
            data: games,
            backgroundColor: hexToRgba(theme.accent, 0.55),
            borderColor: theme.accent,
            borderWidth: 1,
            borderRadius: 5,
            yAxisID: "y",
          },
          {
            type: "line",
            label: "Winrate %",
            data: winrate,
            borderColor: theme.green,
            backgroundColor: theme.green,
            borderWidth: 2,
            pointRadius: 2,
            tension: 0.3,
            yAxisID: "y1",
          },
        ],
      },
      options: chartOptions({
        yTitle: "Games",
        y1Title: "Winrate %",
        y1Min: 0,
        y1Max: 100,
      }),
    });
    return;
  }

  const span = Number(state.chartSpan) || 0;
  const windowSize = Math.max(2, Number(state.chartWindow) || 10);
  const rowsAll = rows
    .slice()
    .sort((a, b) => a.game_start_timestamp - b.game_start_timestamp);
  const rowsAsc = span > 0 ? rowsAll.slice(-span) : rowsAll;
  const labels = rowsAsc.map((m) => shortDate(m.game_start_timestamp));
  const spanText = span > 0 ? `последние ${rowsAsc.length} матчей` : "все матчи выборки";
  let values = [];
  let label = "";
  let color = theme.accent;
  let min = undefined;
  let max = undefined;
  let digits = 0;
  let suffix = "";

  if (state.chart === "winrate") {
    values = rollingAvg(rowsAsc.map((m) => (m.win ? 100 : 0)), windowSize);
    label = `Rolling winrate (${windowSize})`;
    color = theme.accent;
    min = 0;
    max = 100;
    suffix = "%";
    $("#chartSub").textContent = `Скользящий winrate по ${windowSize} играм · ${spanText}`;
  } else if (state.chart === "kda") {
    values = rollingAvg(rowsAsc.map((m) => m.kda), windowSize);
    label = `Rolling KDA (${windowSize})`;
    color = theme.purple;
    digits = 2;
    $("#chartSub").textContent = `Скользящее KDA по ${windowSize} играм · ${spanText}`;
  } else if (state.chart === "cspm") {
    values = rollingAvg(rowsAsc.map((m) => m.cspm), windowSize);
    label = `Rolling CS / min (${windowSize})`;
    color = theme.green;
    digits = 1;
    $("#chartSub").textContent = `Скользящий CS/min по ${windowSize} играм · ${spanText}`;
  } else if (state.chart === "damage") {
    values = rollingAvg(rowsAsc.map((m) => m.damage_to_champions), windowSize);
    label = `Rolling damage (${windowSize})`;
    color = theme.gold;
    digits = 0;
    $("#chartSub").textContent = `Скользящий урон по чемпионам по ${windowSize} играм · ${spanText}`;
  } else if (state.chart === "cpi") {
    const metric =
      CPI_METRICS.find(([key]) => key === state.chartCpi) || CPI_METRICS[0];
    const [, metricLabel, field, colorKey] = metric;
    const validCount = rowsAsc.filter((m) => toNum(m[field]) !== null).length;    values = rollingAvg(rowsAsc.map((m) => m[field]), windowSize, true);
    label = `CPI ${metricLabel} (${windowSize})`;
    color = theme[colorKey] || theme.accent;
    min = 0;
    max = 100;
    digits = 1;
    $("#chartSub").textContent = validCount
      ? `Скользящий CPI · ${metricLabel} · окно ${windowSize} · ${spanText}`
      : `CPI недоступен для этой выборки${rowsAsc.length ? "" : " (нет матчей)"}`;
  } else if (state.chart === "telemetry") {
    const metric =
      TELEMETRY_METRICS.find(([key]) => key === state.chartTelemetry) ||
      TELEMETRY_METRICS[0];
    const [, metricLabel, field, colorKey, metricSuffix, metricDigits, metricMin, metricMax] = metric;
    const validCount = rowsAsc.filter((m) => toNum(m[field]) !== null).length;
    values = rollingAvg(rowsAsc.map((m) => m[field]), windowSize, true);
    label = `Telemetry ${metricLabel} (${windowSize})`;
    color = theme[colorKey] || theme.accent;
    min = metricMin;
    max = metricMax;
    digits = metricDigits;
    suffix = metricSuffix;
    $("#chartSub").textContent = validCount
      ? `Скользящая телеметрия · ${metricLabel} · окно ${windowSize} · ${spanText}`
      : `Метрика недоступна для этой выборки${rowsAsc.length ? "" : " (нет матчей)"}`;
  }

  const gradient = ctx.createLinearGradient(0, 0, 0, 270);
  gradient.addColorStop(0, hexToRgba(color, 0.33));
  gradient.addColorStop(1, hexToRgba(color, 0));

  state.mainChart = new Chart(ctx, {
    type: "line",
    data: {
      labels,
      datasets: [
        {
          label,
          data: values,
          borderColor: color,
          backgroundColor: gradient,
          fill: true,
          borderWidth: 2,
          pointRadius: 0,
          tension: 0.3,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      interaction: { mode: "index", intersect: false },
      plugins: {
        legend: { display: false },
        tooltip: {
          backgroundColor: "#111923",
          borderColor: "#2b3a4e",
          borderWidth: 1,
          titleColor: "#e8eef7",
          bodyColor: "#c8d3e2",
          padding: 10,
          callbacks: {
            label: (item) =>
              `${label}: ${fmt(item.parsed.y, digits)}${suffix}`,
          },
        },
      },
      scales: {
        x: {
          grid: { display: false },
          ticks: { color: "#637086", maxTicksLimit: 10, maxRotation: 0 },
        },
        y: {
          min,
          max,
          grid: { color: "rgba(36,48,65,0.55)" },
          ticks: {
            color: "#637086",
            callback: (v) => `${fmt(v, digits)}${suffix}`,
          },
        },
      },
    },
  });
}

function chartOptions({ yTitle, y1Title, y1Min, y1Max }) {
  return {
    responsive: true,
    maintainAspectRatio: false,
    animation: false,
    interaction: { mode: "index", intersect: false },
    plugins: {
      legend: {
        display: true,
        labels: { color: "#8d9aad", boxWidth: 10, boxHeight: 10, usePointStyle: true },
      },
      tooltip: {
        backgroundColor: "#111923",
        borderColor: "#2b3a4e",
        borderWidth: 1,
        titleColor: "#e8eef7",
        bodyColor: "#c8d3e2",
        padding: 10,
      },
    },
    scales: {
      x: {
        grid: { display: false },
        ticks: { color: "#637086", maxRotation: 35 },
      },
      y: {
        beginAtZero: true,
        title: { display: true, text: yTitle, color: "#637086" },
        grid: { color: "rgba(36,48,65,0.55)" },
        ticks: { color: "#637086" },
      },
      y1: {
        beginAtZero: true,
        min: y1Min,
        max: y1Max,
        position: "right",
        title: { display: true, text: y1Title, color: "#637086" },
        grid: { drawOnChartArea: false },
        ticks: { color: "#637086", callback: (v) => `${v}%` },
      },
    },
  };
}

/* ---------- Rendering: stats table ---------- */

function renderStatsTabs() {
  const tabs = [
    ["champions", "Champions"],
    ["roles", "Roles"],
    ["opponents", "Opponents"],
    ["queues", "Queues"],
  ];
  $("#statsTabs").innerHTML = tabs
    .map(
      ([key, label]) =>
        `<button class="tab ${state.statsTab === key ? "active" : ""}" data-stats="${key}">${label}</button>`
    )
    .join("");
}

function renderStatsTable(rows) {
  renderStatsTabs();
  const tab = state.statsTab;
  const keyFn =
    tab === "champions"
      ? (m) => m.champion
      : tab === "roles"
        ? (m) => m.position || "UNKNOWN"
        : tab === "opponents"
          ? (m) => m.lane_opponent
          : (m) => m.queue_short;

  let groups = groupBy(rows, keyFn);
  const sort = state.statsSort;
  groups.sort((a, b) => {
    const av = sort.field === "label" ? (tab === "roles" ? roleLabel(a.key) : a.key) : a.agg[sort.field];
    const bv = sort.field === "label" ? (tab === "roles" ? roleLabel(b.key) : b.key) : b.agg[sort.field];
    const cmp = compareSortedValues(av, bv, sort.dir);
    return cmp ? cmp : 0;
  });

  const columns = [
    { key: "label", label: tab === "champions" ? "Champion" : tab === "roles" ? "Role" : tab === "opponents" ? "Opponent" : "Queue", type: "text" },
    { key: "total", label: "Games", type: "number" },
    { key: "winrate", label: "WR", type: "number" },
    { key: "kda", label: "KDA", type: "number" },
    { key: "score", label: "CPI", type: "number" },
    { key: "cspm", label: "CS/M", type: "number" },
    { key: "kp", label: "KP", type: "number" },
    { key: "damage", label: "Dmg", type: "number" },
    { key: "gpm", label: "GPM", type: "number" },
    { key: "vision", label: "Vision", type: "number" },
  ];

  const header = columns
    .map((c) => {
      const active = sort.field === c.key;
      const arrow = active ? (sort.dir === "asc" ? " ↑" : " ↓") : "";
      return `<th data-sort="${c.key}" data-type="${c.type}">${c.label}${arrow}</th>`;
    })
    .join("");

  const body = groups
    .map((g) => {
      const label = tab === "roles" ? roleLabel(g.key) : g.key;
      const active =
        (tab === "champions" && state.quick.champion === g.key) ||
        (tab === "roles" && state.quick.role === g.key) ||
        (tab === "opponents" && state.quick.opponent === g.key) ||
        (tab === "queues" && state.quick.queue === g.key);
      let nameCell;
      if (tab === "champions") {
        nameCell = `<div class="stats-name"><img src="${championIcon(g.key)}" alt="">${esc(label)}</div>`;
      } else if (tab === "opponents") {
        nameCell = `<div class="stats-name"><img src="${championIcon(g.key)}" alt="">${esc(label)}</div>`;
      } else if (tab === "roles") {
        nameCell = `<div class="stats-name">${esc(label)}</div>`;
      } else {
        nameCell = `<div class="stats-name"><span class="queue-tag">${esc(label)}</span></div>`;
      }
      return `
        <tr data-stat-tab="${tab}" data-stat-key="${esc(g.key)}" class="${active ? "active" : ""}">
          <td>${nameCell}</td>
          <td>${fmt(g.agg.total)}</td>
          <td style="color:${pctColor(g.agg.winrate)}">${fmtPct(g.agg.winrate, 0)}</td>
          <td style="color:${kdaColor(g.agg.kda)}">${fmt(g.agg.kda, 2)}</td>
          <td>${fmt(g.agg.score, 1)}</td>
          <td>${fmt(g.agg.cspm, 2)}</td>
          <td style="color:${pctColor(g.agg.kp)}">${fmtPct(g.agg.kp, 0)}</td>
          <td>${fmt(g.agg.damage, 0)}</td>
          <td>${fmt(g.agg.gpm, 0)}</td>
          <td>${fmt(g.agg.vision, 1)}</td>
        </tr>
      `;
    })
    .join("");

  $("#statsTable").innerHTML = `
    <thead><tr>${header}</tr></thead>
    <tbody>${body || `<tr><td colspan="${columns.length}" class="muted" style="text-align:center;padding:18px">Нет данных под текущими фильтрами</td></tr>`}</tbody>
  `;
}

/* ---------- Rendering: match list ---------- */

function renderMatchList(rows) {
  state.filtered = rows;
  if (!rows.length) {
    $("#matchList").innerHTML = "";
    showEmpty(
      "Ничего не найдено",
      "Измените фильтры, поиск или выберите другой датасет."
    );
    return;
  }
  hideEmpty();
  const visible = rows.slice(0, state.visibleCount);
  const primary = state.sorts[0];
  const byDate =
    !primary ||
    (primary.field === "game_start_timestamp" && primary.dir === "desc");
  let html = "";

  if (byDate) {
    const groups = new Map();
    for (const m of visible) {
      const key = m.date_key || "Unknown";
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(m);
    }

    for (const [, items] of groups) {
      const wins = items.filter((m) => m.win).length;
      const losses = items.length - wins;
      const first = items[0];
      html += `
        <div class="date-group">
          <div class="date-head">
            <div>
              <span class="date-label">${esc(shortDate(first.game_start_timestamp))}</span>
              <span class="date-sub">${esc(weekday(first.game_start_timestamp))}</span>
            </div>
            <div class="date-sub">${wins}W - ${losses}L · ${fmt(avg(items.map((m) => m.score)), 0)} avg score</div>
          </div>
          ${items.map(renderMatchRow).join("")}
        </div>
      `;
    }
  } else {
    const wins = rows.filter((m) => m.win).length;
    const losses = rows.length - wins;
    html = `
      <div class="date-group">
        <div class="date-head">
          <div>
            <span class="date-label">Sorted results</span>
            <span class="date-sub">${esc(sortDescription())}</span>
          </div>
          <div class="date-sub">${wins}W - ${losses}L · ${fmt(avg(rows.map((m) => m.score)), 0)} avg score</div>
        </div>
        ${visible.map(renderMatchRow).join("")}
      </div>
    `;
  }

  if (visible.length < rows.length) {
    html += `<button id="showMore" class="btn" style="margin:14px auto 0;display:block">Показать ещё ${Math.min(80, rows.length - visible.length)} из ${rows.length - visible.length}</button>`;
  }
  $("#matchList").innerHTML = html;
}

function sortDescription() {
  return state.sorts
    .map(
      (s) =>
        `${fieldDef(s.field, SORT_FIELDS).label} ${s.dir === "asc" ? "↑" : "↓"}`
    )
    .join(" · ");
}

function renderMatchRow(m) {
  const expanded = state.expanded.has(m.match_id);
  const checked = state.selected.has(m.match_id);
  const itemIds = (m.items || []).filter((id) => toNum(id) > 0);
  const items = itemIds.map((id) => itemIcon(id)).join("");
  const itemClass = itemIds.length >= 7 ? "items many" : "items";
  const trinket = toNum(m.trinket) > 0 ? itemIcon(m.trinket, "trinket") : "";
  const spellNames = [m.summoner_spell_1, m.summoner_spell_2].filter(Boolean);
  const spells = spellNames.map((name) => spellIcon(name)).join("");
  const spellTitle = spellNames.join(" + ");
  const opponent = m.lane_opponent || "";
  const queue = m.queue_short || m.queue_name || "Other";
  const kda = `${fmt(m.kills)}/${fmt(m.deaths)}/${fmt(m.assists)}`;
  const score = toNum(m.score);
  const color = scoreColor(score);
  const scoreText = score === null ? "—" : fmt(score, 1);
  const scoreTitle =
    score === null
      ? `CPI недоступен: ${m.cpi_reason || "—"}`
      : `CPI ${fmt(score, 1)}/100 | L ${fmt(m.cpi_laning, 1)} · E ${fmt(m.cpi_economy, 1)} · C ${fmt(m.cpi_combat, 1)} · D ${fmt(m.cpi_discipline, 1)} · O ${fmt(m.cpi_objectives, 1)}`;
  const scoreStyle =
    score === null
      ? "--score:0;--score-color:var(--muted-2)"
      : `--score:${score};--score-color:${color}`;
  const sessionGame = toNum(m.game_number_in_session);
  const dateLabel = shortDate(m.game_start_timestamp);
  return `
    <div class="match-row ${m.win ? "win" : "loss"} ${expanded ? "expanded" : ""} ${checked ? "selected" : ""}" data-id="${esc(m.match_id)}">
      <input type="checkbox" class="match-check" ${checked ? "checked" : ""} aria-label="select match">
      <div class="result-bar"></div>
      <img class="champ-icon" src="${championIcon(m.champion)}" alt="" title="${esc(m.champion)}">
      <div class="spells" title="${esc(spellTitle)}" aria-label="Summoner spells: ${esc(spellTitle)}">${spells}</div>
      <div class="match-main">
        <div class="champ-name">${esc(m.champion)}</div>
        <div class="match-sub">
          <span class="queue-tag">${esc(queue)}</span>
          ${m.had_afk_teammate === true ? `<span class="afk-tag" title="В команде был АФК-союзник (4v5)">[4v5 AFK]</span>` : ""}
          ${sessionGame && sessionGame > 0 ? `<span class="session-tag" title="Game number in session">game ${fmt(sessionGame)} in session</span>` : ""}
          <span>${esc(m.duration_formatted || fmtDuration(m.duration_seconds))}</span>
          <span title="${esc(formatDateTime(m.game_start_timestamp))}">${esc(dateLabel)}</span>
          <span>${formatTime(m.game_start_timestamp)}</span>
          ${m.patch ? `<span>patch ${esc(m.patch)}</span>` : ""}
        </div>
      </div>
      <div class="match-stat">
        <div class="match-stat-label">KDA</div>
        <div class="match-stat-value">${kda} <span class="muted">${fmt(m.kda, 2)}</span></div>
      </div>
      <div class="match-stat">
        <div class="match-stat-label">CS/M</div>
        <div class="match-stat-value">${fmt(m.cspm, 1)}</div>
      </div>
      <div class="match-stat">
        <div class="match-stat-label">KP</div>
        <div class="match-stat-value" style="color:${pctColor(m.kill_participation_pct)}">${fmtPct(m.kill_participation_pct, 0)}</div>
      </div>
      <div class="match-stat telemetry-col" title="my_lane_support_balance_15_pct: баланс присутствия саппорта/лесника на твоей линии 0–15м">
        <div class="match-stat-label">Lane 0-15</div>
        <div class="match-stat-value">${toNum(m.my_lane_support_balance_15_pct) === null ? "—" : `${fmtSigned(m.my_lane_support_balance_15_pct, 0)}%`}</div>
      </div>
      <div class="match-stat telemetry-col" title="dead_time_pct: доля времени матча, проведённая в смерти">
        <div class="match-stat-label">Dead %</div>
        <div class="match-stat-value">${fmtPct(m.dead_time_pct, 0)}</div>
      </div>
      <div class="match-stat telemetry-col" title="control_ward_river_enemy_half_pct: покрытие контроль-вардов в реке/вражеской половине">
        <div class="match-stat-label">Ward %</div>
        <div class="match-stat-value">${fmtPct(m.control_ward_river_enemy_half_pct, 0)}</div>
      </div>
      <div class="${itemClass}">${items}${trinket}</div>
      <div class="opponent">
        <img src="${championIcon(opponent)}" alt="" title="${esc(opponent)}">
        <span class="opponent-name">${esc(opponent || "—")}</span>
      </div>
      <div class="score-ring ${score === null ? "score-na" : ""}" title="${esc(scoreTitle)}" style="${scoreStyle}">
        <span>${scoreText}<small>CPI</small></span>
      </div>
      <div class="chevron">▾</div>
    </div>
    ${expanded ? `<div class="match-details">${renderDetails(m)}</div>` : ""}
  `;
}

function renderCpiBreakdown(m) {
  const score = toNum(m.score);
  if (score === null) {
    return `
      <div class="cpi-breakdown cpi-na">
        <div class="cpi-head"><span>CPI</span><strong>—</strong></div>
        <div class="cpi-na-text">${esc(m.cpi_reason || "Нет данных")}</div>
      </div>
    `;
  }
  const pillars = [
    ["Laning", m.cpi_laning],
    ["Economy", m.cpi_economy],
    ["Combat", m.cpi_combat],
    ["Discipline", m.cpi_discipline],
    ["Objectives", m.cpi_objectives],
  ];
  const bars = pillars
    .map(([label, value]) => {
      const v = toNum(value) ?? 0;
      return `
        <div class="cpi-pillar">
          <div class="cpi-pillar-head"><span>${label}</span><strong>${fmt(v, 1)}</strong></div>
          <div class="cpi-bar"><div style="width:${Math.max(0, Math.min(100, v))}%;background:${scoreColor(v)}"></div></div>
        </div>
      `;
    })
    .join("");
  return `
    <div class="cpi-breakdown">
      <div class="cpi-head">
        <span>CPI</span>
        <strong style="color:${scoreColor(score)}">${fmt(score, 1)}</strong>
        <small>из 100</small>
      </div>
      <div class="cpi-bars">${bars}</div>
      <div class="cpi-mods">
        Weak link: ${m.cpi_weak_link_pen ? `-${fmt(m.cpi_weak_link_pen, 1)}` : "0"}
        · Team context: ${fmtSigned(m.cpi_team_context, 1)}
        · Bounty: ${fmtSigned(m.cpi_bounty_adj, 1)}
        · DGR: ${fmt(m.cpi_dgr, 2)}
      </div>
    </div>
  `;
}

function renderTeamComps(m) {
  const parse = (value) =>
    String(value || "")
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
  const myTeam = parse(m.my_team);
  const enemyTeam = parse(m.enemy_team);
  const renderList = (names, enemy = false) =>
    names.length
      ? names
          .map(
            (name) => `
            <div class="team-champ ${!enemy && name === m.champion ? "me" : ""}" title="${esc(name)}">
              <img src="${championIcon(name)}" alt="">
              <span>${esc(name)}</span>
            </div>
          `
          )
          .join("")
      : '<span class="muted">—</span>';
  return `
    <div class="team-comps">
      <div class="team-comp my-team">
        <div class="team-comp-head"><span>Your team</span><span>${myTeam.length}</span></div>
        <div class="team-comp-list">${renderList(myTeam)}</div>
      </div>
      <div class="team-comp enemy-team">
        <div class="team-comp-head"><span>Enemy team</span><span>${enemyTeam.length}</span></div>
        <div class="team-comp-list">${renderList(enemyTeam, true)}</div>
      </div>
    </div>
  `;
}

function detailTelemetryBlock(title, subtitle, bodyHtml) {
  return `
    <div class="detail-telemetry-block">
      <div class="detail-telemetry-head">
        <div class="detail-telemetry-title">${esc(title)}</div>
        <div class="detail-telemetry-sub">${esc(subtitle)}</div>
      </div>
      ${bodyHtml}
    </div>
  `;
}

function detailStatGrid(items) {
  return `
    <div class="detail-telemetry-grid">
      ${items
        .map(
          ([label, value, title]) => `
          <div class="detail-telemetry-stat" ${title ? `title="${esc(title)}"` : ""}>
            <span>${esc(label)}</span>
            <strong>${value}</strong>
          </div>
        `
        )
        .join("")}
    </div>
  `;
}

function roleHintValue(raw, position, allowedRoles, hintText, formatter) {
  const n = toNum(raw);
  if (n !== null) return formatter(raw);
  if (!allowedRoles.includes(position)) {
    return `<span class="role-hint">${esc(hintText)}</span>`;
  }
  return "—";
}

function renderLanePressureBlock(m) {
  const position = m.position || "";
  const lanerRoles = ["TOP", "MID", "BOTTOM"];
  const presenceRows = [
    ["Ally JG", "ally_jg"],
    ["Enemy JG", "enemy_jg"],
    ["Ally SUP", "ally_sup"],
    ["Enemy SUP", "enemy_sup"],
  ];
  const presenceTable = `
    <table class="compact-table telemetry-table">
      <thead><tr><th>Presence 2–14m</th><th>TOP</th><th>MID</th><th>BOT</th></tr></thead>
      <tbody>
        ${presenceRows
          .map(
            ([label, prefix]) => `
            <tr>
              <td>${label}</td>
              <td>${fmtPct(m[`${prefix}_top_presence_15_pct`], 1)}</td>
              <td>${fmtPct(m[`${prefix}_mid_presence_15_pct`], 1)}</td>
              <td>${fmtPct(m[`${prefix}_bot_presence_15_pct`], 1)}</td>
            </tr>
          `
          )
          .join("")}
      </tbody>
    </table>
  `;
  const pctFmt = (v) => fmtPct(v, 1);
  const intFmt = (v) => fmt(v, 0);
  const balanceFmt = (v) => `${fmtSigned(v, 1)}%`;
  const lanerHint = "только для лайнеров";
  const supHint = "только для SUPPORT";
  const jgHint = "только для JUNGLE";
  const stats = [
    ["My lane balance", roleHintValue(m.my_lane_support_balance_15_pct, position, lanerRoles, lanerHint, balanceFmt), "my_lane_support_balance_15_pct"],
    ["Ally JG my lane", roleHintValue(m.ally_jg_my_lane_presence_15_pct, position, lanerRoles, lanerHint, pctFmt), "Доля киллов на моей линии с участием союзного лесника"],
    ["Enemy JG my lane", roleHintValue(m.enemy_jg_my_lane_presence_15_pct, position, lanerRoles, lanerHint, pctFmt), "Доля киллов на моей линии с участием вражеского лесника"],
    ["Ally SUP my lane", roleHintValue(m.ally_sup_my_lane_presence_15_pct, position, lanerRoles, lanerHint, pctFmt), "Доля киллов на моей линии с участием союзного саппорта"],
    ["Enemy SUP my lane", roleHintValue(m.enemy_sup_my_lane_presence_15_pct, position, lanerRoles, lanerHint, pctFmt), "Доля киллов на моей линии с участием вражеского саппорта"],
    ["Ally JG lane KP", roleHintValue(m.ally_jg_my_lane_kp_15, position, lanerRoles, lanerHint, intFmt), "Киллы/ассисты союзного лесника на моей линии до 15:00"],
    ["Enemy JG lane KP", roleHintValue(m.enemy_jg_my_lane_kp_15, position, lanerRoles, lanerHint, intFmt), "Киллы/ассисты вражеского лесника на моей линии до 15:00"],
    ["Ally SUP lane KP", roleHintValue(m.ally_sup_my_lane_kp_15, position, lanerRoles, lanerHint, intFmt), "Киллы/ассисты союзного саппорта на моей линии до 15:00"],
    ["Enemy SUP lane KP", roleHintValue(m.enemy_sup_my_lane_kp_15, position, lanerRoles, lanerHint, intFmt), "Киллы/ассисты вражеского саппорта на моей линии до 15:00"],
    ["SUP roam", roleHintValue(m.sup_roam_presence_15_pct, position, ["SUPPORT"], supHint, pctFmt), "Кадры 2–14м вне базы и вне BOT (коридор или ≤2500 от ADC); только для SUPPORT"],
    ["SUP mid+top", roleHintValue(m.sup_mid_top_presence_15_pct, position, ["SUPPORT"], supHint, pctFmt), "Кадры 2–14м на MID/TOP (коридор или ≤2500 от лейнера); только для SUPPORT"],
    ["JG lane pressure", roleHintValue(m.jg_lane_pressure_15_pct, position, ["JUNGLE"], jgHint, pctFmt), "Кадры 2–14м на TOP+MID+BOT; только для JUNGLE"],
  ];
  return detailTelemetryBlock(
    "Давление на линиях 0–15м",
    "Присутствие саппорта и лесника по линиям, событийные участия в киллах и роумы",
    `${presenceTable}${detailStatGrid(stats)}`
  );
}

function renderEarlyTempoBlock(m) {
  const fields = [
    ["Lane minions 10m", "lane_minions_first_10m"],
    ["Jungle CS 10m", "jungle_cs_first_10m"],
    ["Enemy JG stolen", "enemy_jg_monsters_stolen"],
    ["Scuttles", "scuttle_crab_kills"],
    ["Max CS adv", "max_cs_adv_lane_opp"],
    ["Max lvl lead", "max_lvl_lead_lane_opp"],
    ["Early laning adv", "early_laning_adv"],
    ["Laning adv", "laning_adv"],
    ["Heal & shield", "effective_heal_and_shielding"],
    ["Save ally", "save_ally_from_death"],
    ["Immobilize+kill", "immobilize_and_kill_with_ally"],
    ["Ward river/enemy", "control_ward_river_enemy_half_pct"],
    ["Vision adv", "vision_score_adv_lane_opp"],
    ["Dodge skillshots", "dodge_skillshots_small_window"],
    ["Land skillshots", "land_skillshots_early"],
    ["Outnumbered kills", "outnumbered_kills"],
    ["JG early lane kills", "kills_on_laners_early_jg"],
    ["Other lane kills", "kills_on_other_lanes_early"],
    ["Epic steals", "epic_monster_steals"],
    ["AFK teammate", "had_afk_teammate"],
  ];
  const position = m.position || "";
  const stats = fields.map(([label, key]) => {
    let value = formatDetailValue(key, m[key]);
    if (key === "kills_on_laners_early_jg" && toNum(m[key]) === null && position !== "JUNGLE") {
      value = `<span class="role-hint">только для JUNGLE</span>`;
    } else if (
      key === "kills_on_other_lanes_early" &&
      toNum(m[key]) === null &&
      ["JUNGLE", "SUPPORT"].includes(position)
    ) {
      value = `<span class="role-hint">только для лайнеров</span>`;
    }
    return [label, value, key];
  });
  return detailTelemetryBlock(
    "Ранний темп и Механика (10м / Challenges)",
    "10-минутный срез CS, перевес над оппонентом, варды, скиллшоты, сейвы и хил/щиты",
    detailStatGrid(stats)
  );
}

function renderDeathMacroBlock(m) {
  const fields = [
    ["Dead time", "dead_time_seconds"],
    ["Dead time %", "dead_time_pct"],
    ["Opp CS on deaths", "opp_cs_during_my_deaths"],
    ["Opp gold on deaths", "opp_gold_during_my_deaths"],
    ["Hoarding 1400g", "hoarding_1400g_minutes_pct"],
    ["Recalls est.", "recalls_estimated_count"],
    ["First dragon", "first_dragon_presence"],
    ["First voidgrubs", "first_voidgrubs_presence"],
    ["Enemy half 15m+", "enemy_half_presence_after_15_pct"],
    ["Dist to ally 15m+", "avg_dist_to_nearest_ally_after_15"],
    ["Team kill bounties", "team_kill_bounties_total"],
    ["Teammate bounties w/ me", "teammates_bounties_with_me"],
    ["Bounty presence %", "team_bounties_presence_pct"],
    ["Team bounties total", "team_bounties_total"],
    ["Bounties collected", "bounties_collected"],
    ["Bounties given", "bounties_given"],
  ];
  const stats = fields.map(([label, key]) => [
    label,
    formatDetailValue(key, m[key]),
    key,
  ]);
  return detailTelemetryBlock(
    "Цена смертей, Ресеты и Макро",
    "Время в смерти, прирост оппонента, хординг золота, бэки, объекты, половина карты и баунти",
    detailStatGrid(stats)
  );
}

function renderDetails(m) {
  const itemHtml = (m.items || [])
    .filter((id) => toNum(id) > 0)
    .map((id) => itemIcon(id))
    .join("");
  const trinket = toNum(m.trinket) > 0 ? itemIcon(m.trinket, "trinket") : "";
  const spells = [m.summoner_spell_1, m.summoner_spell_2]
    .filter(Boolean)
    .map((s) => spellIcon(s))
    .join("");
  const rune = m.primary_rune ? runeIcon(m.primary_rune) : "";

  const known = new Set([
    ...DETAIL_HIDDEN_COLUMNS,
    ...ALL_STATS_EXCLUDE,
    "items",
  ]);
  const telemetryGroupTitles = new Set([
    "Lane pressure 0–15m",
    "Early tempo & mechanics",
    "Death cost, resets & macro",
  ]);
  const groups = DETAIL_GROUPS.map((group) => {
    const entries = group.fields
      .filter(([key]) => key in m || state.columns.includes(key))
      .map(([key, label]) => {
        known.add(key);
        return [key, label, formatDetailValue(key, m[key])];
      });
    return {
      title: group.title,
      entries,
      skip: telemetryGroupTitles.has(group.title),
    };
  }).filter((g) => g.entries.length && !g.skip);

  const other = state.columns
    .filter((key) => !known.has(key))
    .map((key) => [key, key, formatDetailValue(key, m[key])]);
  if (other.length) groups.push({ title: "Other stats", entries: other });

  const body = groups
    .map(
      (g) => `
      <div class="detail-group">
        <h4>${esc(g.title)}</h4>
        <div class="detail-list">
          ${g.entries
            .map(
              ([key, label, value]) => `
              <div class="detail-item">
                <span class="k">${esc(label)}</span>
                <span class="v">${value}</span>
              </div>
            `
            )
            .join("")}
        </div>
      </div>
    `
    )
    .join("");

  return `
    ${renderCpiBreakdown(m)}
    ${renderLanePressureBlock(m)}
    ${renderEarlyTempoBlock(m)}
    ${renderDeathMacroBlock(m)}
    ${renderTeamComps(m)}
    <div class="detail-items">
      ${itemHtml}${trinket}${spells}${rune}
    </div>
    <div class="inventory-note">Финальный инвентарь. Ботинки могли быть проданы под другой слот.</div>
    <div class="detail-grid">${body}</div>
  `;
}

function formatDetailValue(key, value) {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (Array.isArray(value)) return esc(value.join(", "));
  if (key === "duration_seconds") return fmtDuration(value);
  if (key === "game_start_timestamp") return formatDateTime(value);
  if (key === "match_date_utc" || key === "match_date_local") {
    const d = new Date(value);
    if (Number.isNaN(d.getTime())) return esc(value);
    const options = {
      year: "numeric",
      month: "short",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
    };
    if (key === "match_date_utc") options.timeZone = "UTC";
    const text = d.toLocaleString("en-US", options);
    return esc(key === "match_date_utc" ? `${text} UTC` : text);
  }
  if (key === "minutes_since_last_game") return `${fmt(value, 1)} min`;
  if (key === "dead_time_seconds") return fmtDuration(value);
  if (key === "my_lane_support_balance_15_pct") {
    const n = toNum(value);
    return n === null ? "—" : `${fmtSigned(n, 1)}%`;
  }
  if (key === "vision_score_adv_lane_opp") return fmt(value, 2);
  if (key === "avg_dist_to_nearest_ally_after_15") return fmt(value, 0);
  if (key === "control_ward_river_enemy_half_pct") return fmtPct(value, 1);
  if (
    [
      "max_cs_adv_lane_opp",
      "max_lvl_lead_lane_opp",
      "early_laning_adv",
      "laning_adv",
    ].includes(key)
  ) {
    return fmtSigned(value, 1);
  }
  if (
    [
      "lane_minions_first_10m",
      "jungle_cs_first_10m",
      "enemy_jg_monsters_stolen",
      "scuttle_crab_kills",
      "effective_heal_and_shielding",
      "save_ally_from_death",
      "immobilize_and_kill_with_ally",
      "dodge_skillshots_small_window",
      "land_skillshots_early",
      "outnumbered_kills",
      "kills_on_laners_early_jg",
      "kills_on_other_lanes_early",
      "epic_monster_steals",
      "opp_cs_during_my_deaths",
      "opp_gold_during_my_deaths",
      "recalls_estimated_count",
    ].includes(key)
  ) {
    return fmt(value, 1);
  }
  if (key === "item_1_time_diff_vs_opp") return esc(value);
  if (key === "item_1_time_diff_vs_opp_sec") return `${fmtSigned(value, 0)}s`;
  if (key === "cpi_reason") return esc(value);
  if (key === "cpi_weak_link_pen") {
    const penalty = toNum(value) ?? 0;
    return penalty > 0 ? `-${fmt(penalty, 1)}` : "0";
  }
  if (key === "cpi_team_context") return fmtSigned(value, 1);
  if (key === "cpi_bounty_adj") return fmtSigned(value, 1);
  if (key === "cpi_dgr") return fmt(value, 2);
  if (key === "score" || (key.startsWith("cpi_") && typeof value === "number")) {
    return fmt(value, 1);
  }
  if (key.includes("diff")) return fmtSigned(value, 0);
  if (
    key.endsWith("_pct") ||
    key === "kill_participation_pct" ||
    key === "team_damage_pct" ||
    key === "damage_taken_pct" ||
    key === "team_gold_pct"
  ) {
    return fmtPct(value, 1);
  }
  if (typeof value === "number") {
    const digits = ["kda", "cspm", "gpm"].includes(key) ? 2 : 0;
    return fmt(value, digits);
  }
  return esc(value);
}

/* ---------- Empty / loading / toast ---------- */

function showEmpty(title, detail) {
  const el = $("#emptyState");
  el.classList.remove("hidden");
  el.innerHTML = `<strong>${esc(title)}</strong><div>${esc(detail)}</div>`;
}

function hideEmpty() {
  $("#emptyState").classList.add("hidden");
}

function showLoading() {
  $("#loading").classList.remove("hidden");
}

function hideLoading() {
  $("#loading").classList.add("hidden");
}

let toastTimer = null;
function toast(message, isError = false) {
  const el = $("#toast");
  el.textContent = message;
  el.classList.toggle("error", isError);
  el.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), 3200);
}

/* ---------- Toolbar / query panels ---------- */

function renderQueueTabs() {
  const present = QUEUE_ORDER.filter((q) =>
    state.matches.some((m) => m.queue_short === q)
  );
  const tabs = [["all", "All"], ...present.map((q) => [q, q])];
  if (
    state.quick.queue !== "all" &&
    !present.includes(state.quick.queue)
  ) {
    state.quick.queue = "all";
  }
  $("#queueTabs").innerHTML = tabs
    .map(
      ([value, label]) =>
        `<button class="tab ${state.quick.queue === value ? "active" : ""}" data-queue="${esc(value)}">${esc(label)}</button>`
    )
    .join("");
}

function renderToolbarState() {
  renderQueueTabs();
  const count = state.filters.length;
  const badge = $("#filterCount");
  badge.textContent = count;
  badge.classList.toggle("hidden", count === 0);

  const filteredIds = state.filtered.map((m) => m.match_id);
  const selectedVisible = filteredIds.filter((id) => state.selected.has(id)).length;
  $("#selectionCount").textContent = `${state.selected.size} выбрано`;
  const selectAll = $("#selectAll");
  selectAll.checked = filteredIds.length > 0 && selectedVisible === filteredIds.length;
  selectAll.indeterminate = selectedVisible > 0 && selectedVisible < filteredIds.length;

  $("#downloadSelected").disabled = state.selected.size === 0;
  $("#downloadFiltered").disabled = state.filtered.length === 0;
  $("#downloadAll").disabled = state.matches.length === 0;
  $("#downloadRangeBtn").disabled = state.matches.length === 0;
  $("#lastNSelect").value = String(state.lastN);
  $("#downloadFormat").value = state.downloadFormat;
  const hideAfk = $("#hideAfk");
  if (hideAfk) hideAfk.checked = state.hideAfk;
  const search = $("#searchInput");
  if (document.activeElement !== search) search.value = state.search;
}

function fieldDef(key, pool = FILTER_FIELDS) {
  return pool.find((f) => f.key === key) || { key, label: key, type: "text" };
}

function fieldOptions(key) {
  if (key === "result") return ["Win", "Loss"];
  if (key === "side") return ["Blue", "Red"];
  if (key === "position") return ROLE_ORDER.filter((r) => state.matches.some((m) => (m.position || "UNKNOWN") === r));
  if (key === "queue_short") {
    return QUEUE_ORDER.filter((q) => state.matches.some((m) => m.queue_short === q));
  }
  return Array.from(
    new Set(
      state.matches
        .map((m) => m[key])
        .filter((v) => v !== null && v !== undefined && v !== "")
        .map(String)
    )
  ).sort((a, b) => a.localeCompare(b));
}

function opOptions(type) {
  if (type === "boolean") {
    return [
      ["=", "="],
      ["!=", "≠"],
    ];
  }
  return [
    ["=", "="],
    ["!=", "≠"],
    [">", ">"],
    [">=", "≥"],
    ["<", "<"],
    ["<=", "≤"],
    ["contains", "contains"],
    ["not_contains", "not contains"],
  ];
}

function renderFilterValue(f, def) {
  const value = f.value ?? "";
  if (def.type === "select") {
    const options = fieldOptions(f.field);
    return `<select class="filter-value">
      <option value="">—</option>
      ${options
        .map(
          (opt) =>
            `<option value="${esc(opt)}" ${String(opt) === String(value) ? "selected" : ""}>${esc(opt)}</option>`
        )
        .join("")}
    </select>`;
  }
  if (def.type === "number") {
    return `<input class="filter-value" type="number" step="any" value="${esc(value)}">`;
  }
  if (def.type === "date") {
    return `<input class="filter-value" type="date" value="${esc(value)}">`;
  }
  if (def.type === "boolean") {
    return `<select class="filter-value">
      <option value="">—</option>
      <option value="true" ${value === "true" ? "selected" : ""}>Yes</option>
      <option value="false" ${value === "false" ? "selected" : ""}>No</option>
    </select>`;
  }
  return `<input class="filter-value" type="text" value="${esc(value)}" placeholder="value">`;
}

function renderFilterPanel() {
  const rows = state.filters
    .map((f, index) => {
      const def = fieldDef(f.field);
      const ops = opOptions(def.type);
      return `
        <div class="query-row" data-index="${index}">
          <select class="filter-field">
            ${FILTER_FIELDS.map(
              (x) =>
                `<option value="${x.key}" ${x.key === f.field ? "selected" : ""}>${esc(x.label)}</option>`
            ).join("")}
          </select>
          <select class="filter-op">
            ${ops
              .map(
                ([v, l]) =>
                  `<option value="${v}" ${v === f.op ? "selected" : ""}>${l}</option>`
              )
              .join("")}
          </select>
          ${renderFilterValue(f, def)}
          <button class="icon-btn filter-remove" title="Удалить">×</button>
        </div>
      `;
    })
    .join("");

  $("#filterPanel").innerHTML = `
    <div class="query-title">
      <strong>Filters</strong>
      <span>Совпадение:
        <select id="filterMode" class="input compact">
          <option value="all" ${state.filterMode === "all" ? "selected" : ""}>все условия</option>
          <option value="any" ${state.filterMode === "any" ? "selected" : ""}>любое условие</option>
        </select>
      </span>
    </div>
    <div class="query-rows">${rows || '<div class="muted" style="font-size:12px">Нет условий. Добавьте фильтр.</div>'}</div>
    <div class="query-actions">
      <button id="addFilter" class="btn">+ Add filter</button>
      <button id="applyFilters" class="btn btn-primary">Apply</button>
      <button id="clearFilters" class="btn btn-ghost">Clear</button>
    </div>
  `;
}

function syncFiltersFromDom() {
  const panel = $("#filterPanel");
  const rows = $$(".query-row", panel);
  if (!rows.length) {
    state.filters = [];
    return;
  }
  state.filters = rows.map((row) => ({
    field: $(".filter-field", row).value,
    op: $(".filter-op", row).value,
    value: $(".filter-value", row).value,
  }));
}

function renderSortPanel() {
  const rows = state.sorts
    .map((s, index) => {
      const def = fieldDef(s.field, SORT_FIELDS);
      return `
        <div class="query-row sort-row" data-index="${index}">
          <select class="sort-field">
            ${SORT_FIELDS.map(
              (x) =>
                `<option value="${x.key}" ${x.key === s.field ? "selected" : ""}>${esc(x.label)}</option>`
            ).join("")}
          </select>
          <select class="sort-dir">
            <option value="desc" ${s.dir === "desc" ? "selected" : ""}>descending</option>
            <option value="asc" ${s.dir === "asc" ? "selected" : ""}>ascending</option>
          </select>
          <button class="icon-btn sort-remove" title="Удалить">×</button>
        </div>
      `;
    })
    .join("");

  $("#sortPanel").innerHTML = `
    <div class="query-title">
      <strong>Sort</strong>
      <span>Приоритет сверху вниз · условия &gt;, &lt; — в Filters</span>
    </div>
    <div class="query-rows">${rows}</div>
    <div class="query-actions">
      <button id="addSort" class="btn">+ Add sort</button>
      <button id="applySorts" class="btn btn-primary">Apply</button>
      <button id="clearSorts" class="btn btn-ghost">Reset</button>
    </div>
  `;
}

function syncSortsFromDom() {
  const panel = $("#sortPanel");
  const rows = $$(".query-row", panel);
  state.sorts = rows.map((row) => ({
    field: $(".sort-field", row).value,
    dir: $(".sort-dir", row).value,
  }));
  if (!state.sorts.length) {
    state.sorts = [{ field: "game_start_timestamp", dir: "desc" }];
  }
}

/* ---------- Data loading ---------- */

async function api(url, options) {
  const res = await fetch(url, options);
  if (!res.ok) {
    let message = res.statusText;
    try {
      const data = await res.json();
      message = data.error || message;
    } catch {
      /* ignore */
    }
    throw new Error(message);
  }
  return res;
}

async function loadDatasets() {
  showLoading();
  try {
    const res = await api("/api/datasets");
    const data = await res.json();
    state.datasets = data.datasets || [];
    renderDatasetSelect();
    if (!state.datasets.length) {
      $("#datasetMeta").textContent = "";
      showEmpty(
        "Нет CSV-файлов",
        "Сначала запустите экспорт матчей — файлы появятся в папке exports/."
      );
      hideLoading();
      return;
    }
    const current = state.dataset && state.datasets.some((d) => d.id === state.dataset)
      ? state.dataset
      : data.default || state.datasets[0].id;
    await loadDataset(current);
  } catch (err) {
    hideLoading();
    showEmpty("Ошибка загрузки", err.message);
    toast(`Ошибка: ${err.message}`, true);
  }
}

function renderDatasetSelect() {
  const select = $("#datasetSelect");
  select.innerHTML = state.datasets
    .map((d) => {
      const dates = d.start && d.end ? ` · ${d.start}—${d.end}` : "";
      return `<option value="${esc(d.id)}">${esc(d.label)} — ${fmt(d.rows)} games${esc(dates)}</option>`;
    })
    .join("");
  if (state.dataset) select.value = state.dataset;
}

async function loadDataset(id) {
  showLoading();
  try {
    const res = await api(`/api/data?dataset=${encodeURIComponent(id)}`);
    const data = await res.json();
    state.dataset = id;
    state.matches = data.matches || [];
    state.meta = data.meta || {};
    state.columns = data.columns || [];
    state.datasetMeta = data.dataset_meta || null;
    state.paramsAccount = data.params_account || null;
    const downloadDates = state.matches
      .map((m) => m.date_key)
      .filter(Boolean)
      .sort();
    if ($("#downloadStartDate")) {
      $("#downloadStartDate").value = downloadDates[0] || "";
      $("#downloadEndDate").value = downloadDates[downloadDates.length - 1] || "";
    }
    state.filters = [];
    state.filterMode = "all";
    state.sorts = [{ field: "game_start_timestamp", dir: "desc" }];
    state.quick = { queue: "all", champion: null, role: null, opponent: null };
    state.search = "";
    state.lastN = 0;
    state.hideAfk = false;
    state.selected.clear();
    state.expanded.clear();
    state.championPage.selected.clear();
    state.visibleCount = 80;
    state.statsSort = { field: "total", dir: "desc" };
    state.chart = "winrate";
    state.chartTelemetry = "lane_balance";
    $("#filterPanel").classList.add("hidden");
    $("#sortPanel").classList.add("hidden");
    renderAll();
    if (state.championPage.open) renderChampionPage();
    hideLoading();
  } catch (err) {
    hideLoading();
    showEmpty("Не удалось загрузить датасет", err.message);
    toast(`Ошибка: ${err.message}`, true);
  }
}

function renderAll() {
  const filtered = getFiltered();
  state.filtered = filtered;
  renderTopbar();
  renderSummary(filtered);
  renderTelemetrySummary(filtered);
  renderSidebar();
  renderCharts(filtered);
  renderStatsTable(filtered);
  renderMatchList(filtered);
  renderToolbarState();
}

/* ---------- Actions ---------- */

function toggleQuick(kind, value) {
  if (kind === "queue") {
    state.quick.queue = state.quick.queue === value ? "all" : value;
  } else if (kind === "champion") {
    state.quick.champion = state.quick.champion === value ? null : value;
  } else if (kind === "role") {
    state.quick.role = state.quick.role === value ? null : value;
  } else if (kind === "opponent") {
    state.quick.opponent = state.quick.opponent === value ? null : value;
  }
  state.visibleCount = 80;
  renderAll();
}

function toggleSelection(id, checked) {
  if (checked) state.selected.add(id);
  else state.selected.delete(id);
  renderToolbarState();
}

function setAllSelected(checked) {
  if (checked) {
    for (const m of state.filtered) state.selected.add(m.match_id);
  } else {
    for (const m of state.filtered) state.selected.delete(m.match_id);
  }
  renderMatchList(state.filtered);
  renderToolbarState();
}

async function downloadMatches(ids, label, extra = {}) {
  const format = state.downloadFormat;
  if (ids !== null && (!ids || !ids.length)) {
    toast("Сначала выделите матчи", true);
    return;
  }
  try {
    toast("Готовлю файл...");
    const res = await api("/api/export", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        dataset: state.dataset,
        ids,
        format,
        ...extra,
      }),
    });
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    const stamp = new Date()
      .toISOString()
      .replace(/[-:T]/g, "")
      .slice(0, 14);
    a.download = `${label}_${stamp}.${format}`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1500);
    toast("Файл скачан");
  } catch (err) {
    toast(`Ошибка экспорта: ${err.message}`, true);
  }
}

/* ---------- New export modal ---------- */

function setExportMode(mode) {
  const value = mode === "date_range" ? "date_range" : "count";
  const input = $("#expMode");
  if (input) input.value = value;
  $$("#expModeTabs [data-export-mode]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.exportMode === value);
  });
  const isRange = value === "date_range";
  $("#expCountField").classList.toggle("hidden", isRange);
  $("#expStartField").classList.toggle("hidden", !isRange);
  $("#expEndField").classList.toggle("hidden", !isRange);
  $("#expDateHint").classList.toggle("hidden", !isRange);
  $("#expOutputField").classList.toggle("span-2", isRange);
  if (isRange) {
    if (!$("#expEndDate").value) {
      $("#expEndDate").value = localDateKey(new Date());
    }
    if (!$("#expStartDate").value) {
      const d = new Date();
      d.setDate(d.getDate() - 30);
      $("#expStartDate").value = localDateKey(d);
    }
  }
}

function readExportForm() {
  return {
    api_key: $("#expApiKey").value.trim(),
    riot_id: $("#expRiotId").value.trim(),
    count: $("#expCount").value.trim() || "20",
    queue: $("#expQueue").value,
    output: $("#expOutput").value.trim(),
    mode: $("#expMode").value || "count",
    start_date: $("#expStartDate").value,
    end_date: $("#expEndDate").value,
  };
}

async function openExportModal() {
  $("#exportModal").classList.remove("hidden");
  $("#exportProgress").classList.add("hidden");
  $("#exportLog").textContent = "";
  $("#exportStatusText").textContent = "Ожидание...";
  $("#exportProgressText").textContent = "";
  $("#exportProgressFill").style.width = "0%";
  $("#exportProgressFill").classList.remove("indeterminate");
  $("#expRunBtn").disabled = false;
  $("#expSaveBtn").disabled = false;

  try {
    const res = await api("/api/settings");
    const data = await res.json();
    const settings = data.settings || {};
    $("#expApiKey").value = settings.api_key || "";
    $("#expRiotId").value = settings.riot_id || "";
    $("#expCount").value = settings.count || "20";
    $("#expQueue").value = settings.queue || "solo";
    $("#expOutput").value = settings.output || "";
    $("#expStartDate").value = settings.start_date || "";
    $("#expEndDate").value = settings.end_date || "";
    setExportMode(settings.mode || "count");
  } catch (err) {
    toast(`Не удалось прочитать params.txt: ${err.message}`, true);
  }

  if (state.exportJob) {
    try {
      const res = await api(`/api/export/status/${state.exportJob}`);
      const job = await res.json();
      renderExportProgress(job);
      if (job.status === "queued" || job.status === "running") {
        $("#expRunBtn").disabled = true;
        $("#expSaveBtn").disabled = true;
        startExportPolling(state.exportJob);
      }
    } catch {
      /* ignore */
    }
  }
}

function closeExportModal() {
  $("#exportModal").classList.add("hidden");
}

function renderExportProgress(job) {
  const lines = job.lines || [];
  const log = $("#exportLog");
  log.textContent = lines.slice(-250).join("\n");
  log.scrollTop = log.scrollHeight;

  const status = job.status || "queued";
  $("#exportStatusText").textContent =
    status === "done"
      ? "Готово"
      : status === "error"
        ? "Ошибка"
        : status === "running"
          ? "Выполняется..."
          : "В очереди...";

  const fill = $("#exportProgressFill");
  fill.classList.remove("indeterminate");
  const progress = job.progress;
  if (status === "done") {
    fill.style.width = "100%";
    $("#exportProgressText").textContent = job.output
      ? job.output.split(/[\\/]/).pop()
      : "";
  } else if (progress && progress.total) {
    const pct = Math.min(100, (progress.current / progress.total) * 100);
    fill.style.width = `${pct}%`;
    $("#exportProgressText").textContent = `${progress.current} / ${progress.total}`;
  } else if (progress && progress.current !== null && progress.current !== undefined) {
    fill.classList.add("indeterminate");
    fill.style.width = "";
    $("#exportProgressText").textContent = `матчей: ${progress.current}`;
  } else {
    fill.style.width = "4%";
    $("#exportProgressText").textContent = "";
  }

  if (status === "done" || status === "error") {
    $("#expRunBtn").disabled = false;
    $("#expSaveBtn").disabled = false;
  }
}

async function saveExportSettings() {
  const settings = readExportForm();
  try {
    const res = await api("/api/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(settings),
    });
    await res.json();
    toast("Настройки сохранены в params.txt");
    await loadDatasets();
  } catch (err) {
    toast(`Не удалось сохранить: ${err.message}`, true);
  }
}

async function runExport() {
  const settings = readExportForm();
  const save = $("#expSave").checked;
  $("#expRunBtn").disabled = true;
  $("#expSaveBtn").disabled = true;
  $("#exportProgress").classList.remove("hidden");
  $("#exportStatusText").textContent = "Запускаю...";
  $("#exportProgressText").textContent = "";
  $("#exportProgressFill").style.width = "4%";
  $("#exportProgressFill").classList.remove("indeterminate");
  $("#exportLog").textContent = "";

  try {
    const res = await api("/api/export/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ...settings, save }),
    });
    const data = await res.json();
    state.exportJob = data.job_id;
    const rangeNote = settings.mode === "date_range" ? " (по датам)" : "";
    toast(
      save
        ? `Настройки сохранены, экспорт${rangeNote} запущен`
        : `Экспорт${rangeNote} запущен`
    );
    startExportPolling(data.job_id);
  } catch (err) {
    $("#expRunBtn").disabled = false;
    $("#expSaveBtn").disabled = false;
    $("#exportProgress").classList.add("hidden");
    $("#exportProgressFill").classList.remove("indeterminate");
    toast(`Не удалось запустить: ${err.message}`, true);
  }
}

function startExportPolling(jobId) {
  if (state.exportTimer) clearInterval(state.exportTimer);
  state.exportTimer = setInterval(async () => {
    try {
      const res = await api(`/api/export/status/${jobId}`);
      const job = await res.json();
      renderExportProgress(job);
      if (job.status === "done" || job.status === "error") {
        clearInterval(state.exportTimer);
        state.exportTimer = null;
        if (job.status === "done") {
          toast("Экспорт завершён, обновляю датасеты...");
          await loadDatasets();
        } else {
          toast("Экспорт завершился с ошибкой", true);
        }
      }
    } catch (err) {
      clearInterval(state.exportTimer);
      state.exportTimer = null;
      toast(`Ошибка статуса экспорта: ${err.message}`, true);
    }
  }, 1000);
}

/* ---------- CPI export ---------- */

function updateCpiDateVisibility() {
  const show = $("#cpiScope").value === "dates";
  $$(".cpi-date-field").forEach((el) => {
    el.classList.toggle("hidden", !show);
  });
}

function openCpiExportModal() {
  $("#cpiExportModal").classList.remove("hidden");
  $("#cpiScope").value = state.selected.size ? "selected" : "dates";
  const dates = state.matches
    .map((m) => m.date_key)
    .filter(Boolean)
    .sort();
  if (!$("#cpiStart").value) $("#cpiStart").value = dates[0] || "";
  if (!$("#cpiEnd").value) $("#cpiEnd").value = dates[dates.length - 1] || "";
  updateCpiDateVisibility();
}

function closeCpiExportModal() {
  $("#cpiExportModal").classList.add("hidden");
}

function showCpiExplanation(text, count) {
  $("#cpiExplainText").value = text;
  $("#cpiExplainSub").textContent = `${count} матчей · формула и breakdown по столпам`;
  $("#cpiExplainModal").classList.remove("hidden");
}

function closeCpiExplanation() {
  $("#cpiExplainModal").classList.add("hidden");
}

async function copyCpiExplanation() {
  const text = $("#cpiExplainText").value;
  try {
    await navigator.clipboard.writeText(text);
    toast("Объяснение скопировано");
  } catch {
    const area = $("#cpiExplainText");
    area.focus();
    area.select();
    try {
      document.execCommand("copy");
      toast("Объяснение скопировано");
    } catch {
      toast("Не удалось скопировать — выделите текст вручную", true);
    }
  }
}

async function runCpiExport() {
  const scope = $("#cpiScope").value;
  const format = $("#cpiFormat").value;
  const payload = { dataset: state.dataset, format };

  if (scope === "selected") {
    payload.ids = Array.from(state.selected);
    if (!payload.ids.length) {
      toast("Сначала выделите матчи", true);
      return;
    }
  } else if (scope === "dates") {
    payload.start_date = $("#cpiStart").value;
    payload.end_date = $("#cpiEnd").value;
    if (!payload.start_date && !payload.end_date) {
      toast("Укажите хотя бы одну дату", true);
      return;
    }
  }

  $("#cpiExportRun").disabled = true;
  try {
    const res = await api("/api/cpi-export", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    const isCsv = format === "csv" || format === "csv_ext";
    const blob = new Blob([data.content], {
      type: isCsv ? "text/csv;charset=utf-8" : "text/plain;charset=utf-8",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = data.filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1500);
    closeCpiExportModal();
    showCpiExplanation(data.explanation, data.count);
    toast(`Выгружено матчей: ${data.count}`);
  } catch (err) {
    toast(`Ошибка CPI export: ${err.message}`, true);
  } finally {
    $("#cpiExportRun").disabled = false;
  }
}

async function shutdownDashboard() {
  if (!window.confirm("Остановить сервер дашборда?")) return;
  try {
    await fetch("/api/shutdown", { method: "POST" });
  } catch {
    /* server may already be stopping */
  }
  document.body.innerHTML = `
    <div class="shutdown-screen">
      <div>
        <h2>Сервер остановлен</h2>
        <p>Можно закрыть вкладку. Запустить снова — ярлык <strong>LoL Match Dashboard</strong>.</p>
      </div>
    </div>
  `;
}

/* ---------- Champion stats page ---------- */

function localDateKey(date) {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, "0");
  const d = String(date.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

function championPeriodRows() {
  const page = state.championPage;
  const all = state.matches.slice();
  if (page.period === "all") return all;

  if (page.period === "patch") {
    const latest = all
      .slice()
      .sort((a, b) => b.game_start_timestamp - a.game_start_timestamp)[0];
    return latest ? all.filter((m) => m.patch === latest.patch) : [];
  }

  if (page.period === "custom") {
    const start = page.start;
    const end = page.end;
    return all.filter(
      (m) =>
        (!start || m.date_key >= start) &&
        (!end || m.date_key <= end)
    );
  }

  const days = Number(page.period);
  const today = new Date();
  const cutoff = new Date(today.getFullYear(), today.getMonth(), today.getDate());
  cutoff.setDate(cutoff.getDate() - (days - 1));
  const cutoffKey = localDateKey(cutoff);
  return all.filter((m) => m.date_key >= cutoffKey);
}

function championPeriodLabel() {
  const page = state.championPage;
  if (page.period === "all") return "All time";
  if (page.period === "patch") {
    const latest = state.matches
      .slice()
      .sort((a, b) => b.game_start_timestamp - a.game_start_timestamp)[0];
    return latest ? `Patch ${latest.patch}` : "Patch";
  }
  if (page.period === "custom") {
    return `${page.start || "…"} — ${page.end || "…"}`;
  }
  return `Last ${page.period} days`;
}

function summonerSpellKey(m) {
  const spells = [m.summoner_spell_1, m.summoner_spell_2].filter(Boolean);
  return spells.length ? spells.join(" + ") : m.summoner_spells || "";
}

function championRowFilterMatches(m, filter) {
  if (!filter) return true;
  if (filter.type === "rune") return (m.primary_rune || "") === filter.key;
  if (filter.type === "spells") return summonerSpellKey(m) === filter.key;
  if (filter.type === "opponent") return (m.lane_opponent || "") === filter.key;
  return true;
}

function renderChampionRowFilterBar() {
  const filter = state.championPage.rowFilter;
  if (!filter) return "";
  const labels = {
    rune: "Rune",
    spells: "Summoner spells",
    opponent: "Opponent",
  };
  let icons = "";
  if (filter.type === "rune") {
    icons = runeIcon(filter.key) || `<img src="${PLACEHOLDER}" alt="">`;
  } else if (filter.type === "spells") {
    icons = filter.key
      .split(" + ")
      .map((name) => spellIcon(name) || `<img src="${PLACEHOLDER}" alt="">`)
      .join("");
  } else if (filter.type === "opponent") {
    icons = `<img src="${championIcon(filter.key)}" alt="">`;
  }
  return `
    <div class="champion-row-filter">
      <div class="champion-row-filter-main">
        <span class="champion-row-filter-label">Фильтр по строке</span>
        <span class="champion-row-filter-chip">
          ${icons}
          <span>${esc(labels[filter.type] || "Filter")}: <strong>${esc(filter.key)}</strong></span>
        </span>
      </div>
      <button class="btn btn-ghost" data-champion-clear-row-filter>Сбросить фильтр</button>
    </div>
  `;
}

function openChampionPage(champion = null) {
  state.championPage.open = true;
  state.championPage.champion = champion;
  state.championPage.rowFilter = null;
  state.championPage.period = "all";
  state.championPage.start = null;
  state.championPage.end = null;
  state.championPage.sort = { field: "total", dir: "desc" };
  state.championPage.search = "";
  state.championPage.chart = "winrate";
  state.championPage.allStats = false;
  state.championPage.csvMode = "all";
  state.championPage.selected = new Set();
  state.championPage.visibleKeys = [];
  state.championPage.allGroupCount = 0;
  $("#championPage").classList.remove("hidden");
  $("#championPage").scrollTop = 0;
  renderChampionPage();
}

function closeChampionPage() {
  state.championPage.open = false;
  state.championPage.rowFilter = null;
  $("#championPage").classList.add("hidden");
  if (state.championChart) {
    state.championChart.destroy();
    state.championChart = null;
  }
}

function renderChampionPeriodTabs() {
  const tabs = [
    ["all", "All time"],
    ["7", "7 days"],
    ["30", "30 days"],
    ["90", "90 days"],
    ["patch", "Patch"],
    ["custom", "Custom"],
  ];
  $("#championPeriodTabs").innerHTML = tabs
    .map(
      ([value, label]) =>
        `<button class="tab ${state.championPage.period === value ? "active" : ""}" data-champion-period="${value}">${label}</button>`
    )
    .join("");
}

function championSummaryCards(agg) {
  return `
    <div class="champion-summary">
      <div class="summary-card">
        <div class="summary-label">Games</div>
        <div class="summary-value">${fmt(agg.total)}</div>
        <div class="summary-sub">${fmt(agg.wins)}W - ${fmt(agg.losses)}L</div>
      </div>
      <div class="summary-card">
        <div class="summary-label">Winrate</div>
        <div class="summary-value" style="color:${pctColor(agg.winrate)}">${Math.round(agg.winrate)}%</div>
        <div class="summary-sub">${fmt(agg.streak)} ${agg.streakType || ""} streak</div>
      </div>
      <div class="summary-card">
        <div class="summary-label">KDA</div>
        <div class="summary-value" style="color:${kdaColor(agg.kda)}">${fmt(agg.kda, 2)}</div>
        <div class="summary-sub" style="color:${pctColor(agg.kp)}">${fmtPct(agg.kp, 1)} KP</div>
      </div>
      <div class="summary-card">
        <div class="summary-label">CS / min</div>
        <div class="summary-value">${fmt(agg.cspm, 2)}</div>
        <div class="summary-sub">${fmt(agg.gpm, 1)} GPM</div>
      </div>
      <div class="summary-card">
        <div class="summary-label">Vision / min</div>
        <div class="summary-value">${fmt(agg.vspm, 2)}</div>
        <div class="summary-sub">${fmt(agg.vision, 1)} vision score</div>
      </div>
      <div class="summary-card">
        <div class="summary-label">Avg CPI</div>
        <div class="summary-value">${fmt(agg.score, 1)}</div>
        <div class="summary-sub">${fmt(agg.damage, 0)} damage</div>
      </div>
    </div>
  `;
}

function renderChampionPage() {
  const page = state.championPage;
  const rows = championPeriodRows();
  let champRows = page.champion
    ? rows.filter((m) => m.champion === page.champion)
    : rows;
  if (page.champion && page.rowFilter) {
    champRows = champRows.filter((m) =>
      championRowFilterMatches(m, page.rowFilter)
    );
  }

  $("#championPageTitle").textContent = page.champion || "Champion stats";
  $("#championPageSub").textContent = `${championPeriodLabel()} · ${fmt(champRows.length)} games · ${state.datasetMeta?.label || ""}`;
  $("#championBack").classList.toggle("hidden", !page.champion);
  $("#championCustomRange").classList.toggle("hidden", page.period !== "custom");
  $("#championPageBody").classList.toggle("champion-list-view", !page.champion);

  if (page.period === "custom") {
    const dates = state.matches
      .map((m) => m.date_key)
      .filter(Boolean)
      .sort();
    if (!page.start) page.start = dates[0] || "";
    if (!page.end) page.end = dates[dates.length - 1] || "";
    $("#championStart").value = page.start || "";
    $("#championEnd").value = page.end || "";
  }

  renderChampionPeriodTabs();
  if (state.championChart) {
    state.championChart.destroy();
    state.championChart = null;
  }
  $("#championPageBody").innerHTML = page.champion
    ? renderChampionDetail(champRows, page.champion)
    : renderChampionList(rows);
  if (!page.champion) updateChampionSelectionUI();

  if (page.champion) renderChampionChart(champRows);
  syncChampionTopOffset();
}

function syncChampionTopOffset() {
  const page = $("#championPage");
  const top = document.querySelector(".champion-page-top");
  if (!page || !top) return;
  page.style.setProperty("--champion-top-h", `${top.offsetHeight}px`);
}

function statLabel(key) {
  if (STAT_LABEL_OVERRIDES[key]) return STAT_LABEL_OVERRIDES[key];
  if (DETAIL_LABELS.has(key)) return DETAIL_LABELS.get(key);
  const text = key
    .replace(/_at_(\d+)/g, " @$1")
    .replace(/_pct\b/g, " %")
    .replace(/_/g, " ");
  return (text.charAt(0).toUpperCase() + text.slice(1))
    .replace(/\bcs\b/gi, "CS")
    .replace(/\bcpi\b/gi, "CPI")
    .replace(/\bdgr\b/gi, "DGR")
    .replace(/\bgpm\b/gi, "GPM")
    .replace(/\bcc\b/gi, "CC");
}

function statDigits(key) {
  if (key === "kda" || key === "cspm" || key === "gpm" || key === "vspm") return 2;
  if (key.endsWith("_pct") || key.startsWith("cpi_") || key === "score") return 1;
  if (key.includes("diff")) return key.startsWith("level") ? 1 : 0;
  if (
    /(seconds|_sec$|gold|damage|cs$|cs_|vision|wards|kills|deaths|assists|bounties|plates|towers|dragons|barons|heralds|voidgrubs|inhibs|time_ccing_others)/.test(
      key
    )
  ) {
    return 0;
  }
  return 1;
}

function allStatColumns() {
  if (!state.columns.length || !state.matches.length) return [];
  const types = new Map();
  for (const key of state.columns) {
    if (ALL_STATS_EXCLUDE.has(key)) continue;
    for (const row of state.matches) {
      const value = row[key];
      if (value !== null && value !== undefined) {
        types.set(key, typeof value);
        break;
      }
    }
  }
  const columns = [];
  for (const key of state.columns) {
    const type = types.get(key);
    if (type === "boolean") {
      columns.push({ key, label: statLabel(key), type: "bool" });
    } else if (type === "number") {
      columns.push({ key, label: statLabel(key), type: "number" });
    }
  }
  return columns;
}

function championListData(rows) {
  const page = state.championPage;
  const agg = aggregate(rows);
  const allGroups = groupBy(rows, (m) => m.champion);

  const extraColumns = page.allStats ? allStatColumns() : [];
  if (extraColumns.length) {
    for (const group of allGroups) {
      const stats = {};
      for (const col of extraColumns) {
        if (col.type === "bool") {
          stats[col.key] = group.rows.length
            ? (group.rows.filter((m) => !!m[col.key]).length / group.rows.length) * 100
            : null;
        } else {
          stats[col.key] = avg(group.rows.map((m) => m[col.key]));
        }
      }
      group.stats = stats;
    }
  }

  const baseColumns = [
    { key: "label", label: "Champion", type: "text" },
    { key: "total", label: "Games", type: "number" },
    { key: "winrate", label: "WR", type: "number" },
    { key: "kda", label: "KDA", type: "number" },
    { key: "score", label: "CPI", type: "number" },
    { key: "cspm", label: "CS/M", type: "number" },
    { key: "vspm", label: "Vis/M", type: "number" },
    { key: "kp", label: "KP", type: "number" },
    { key: "damage", label: "Dmg", type: "number" },
    { key: "gpm", label: "GPM", type: "number" },
  ];
  const columns = extraColumns.length
    ? [...baseColumns, ...extraColumns]
    : baseColumns;

  const sort = page.sort;
  const sortValue = (group, field) => {
    if (field === "label") return group.key;
    if (group.stats && Object.prototype.hasOwnProperty.call(group.stats, field)) {
      return group.stats[field];
    }
    return group.agg[field];
  };
  allGroups.sort((a, b) => {
    const cmp = compareSortedValues(sortValue(a, sort.field), sortValue(b, sort.field), sort.dir);
    return cmp ? cmp : 0;
  });

  const query = (page.search || "").trim().toLowerCase();
  const groups = query
    ? allGroups.filter((g) => g.key.toLowerCase().includes(query))
    : allGroups;

  return { agg, allGroups, groups, extraColumns, columns };
}

function updateChampionSelectionUI() {
  const page = state.championPage;
  const visible = page.visibleKeys || [];
  const selectedVisible = visible.filter((key) => page.selected.has(key)).length;
  const count = $("#championSelectionCount");
  if (count) count.textContent = `${page.selected.size} выбрано`;
  const selectAll = $("#championSelectAll");
  if (selectAll) {
    selectAll.checked = visible.length > 0 && selectedVisible === visible.length;
    selectAll.indeterminate = selectedVisible > 0 && selectedVisible < visible.length;
  }
  const selectedBtn = $("#championDownloadSelected");
  if (selectedBtn) selectedBtn.disabled = page.selected.size === 0;
  const filteredBtn = $("#championDownloadFiltered");
  if (filteredBtn) filteredBtn.disabled = visible.length === 0;
  const allBtn = $("#championDownloadAll");
  if (allBtn) allBtn.disabled = !(page.allGroupCount > 0);
}

function csvField(value) {
  if (value === null || value === undefined) return "";
  const text = String(value);
  return /[",\r\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

function csvAggNumber(value, digits) {
  const num = toNum(value);
  if (num === null) return "";
  return String(Number(num.toFixed(digits)));
}

function buildChampionCsv(groups, extraColumns, mode = "all") {
  if (mode === "cpi_only") {
    const lines = [["Champion", "CPI"].map(csvField).join(",")];
    for (const g of groups) {
      lines.push([g.key, csvAggNumber(g.agg.score, 2)].map(csvField).join(","));
    }
    return lines.join("\r\n") + "\r\n";
  }

  const extra = (extraColumns || []).filter(
    (col) => mode !== "no_cpi" || !col.key.startsWith("cpi_")
  );
  const includeCpi = mode !== "no_cpi";
  const headers = [
    "Champion",
    "Games",
    "Wins",
    "Losses",
    "Winrate %",
    "KDA",
    ...(includeCpi ? ["CPI"] : []),
    "CS/M",
    "Vis/M",
    "KP %",
    "Dmg",
    "GPM",
    ...extra.map((col) =>
      col.type === "bool" ? `${col.label} %` : col.label
    ),
  ];
  const lines = [headers.map(csvField).join(",")];
  for (const g of groups) {
    const values = [
      g.key,
      g.agg.total,
      g.agg.wins,
      g.agg.losses,
      csvAggNumber(g.agg.winrate, 2),
      csvAggNumber(g.agg.kda, 2),
      ...(includeCpi ? [csvAggNumber(g.agg.score, 2)] : []),
      csvAggNumber(g.agg.cspm, 2),
      csvAggNumber(g.agg.vspm, 2),
      csvAggNumber(g.agg.kp, 2),
      csvAggNumber(g.agg.damage, 0),
      csvAggNumber(g.agg.gpm, 0),
      ...extra.map((col) => csvAggNumber(g.stats?.[col.key], 2)),
    ];
    lines.push(values.map(csvField).join(","));
  }
  return lines.join("\r\n") + "\r\n";
}

function downloadChampionCsv(scope) {
  const page = state.championPage;
  const data = championListData(championPeriodRows());
  let groups;
  if (scope === "selected") {
    groups = data.allGroups.filter((g) => page.selected.has(g.key));
    if (!groups.length) {
      toast("Сначала выделите чемпионов", true);
      return;
    }
  } else if (scope === "filtered") {
    groups = data.groups;
    if (!groups.length) {
      toast("Нет чемпионов для выгрузки", true);
      return;
    }
  } else {
    groups = data.allGroups;
    if (!groups.length) {
      toast("Нет данных для выгрузки", true);
      return;
    }
  }

  const mode = page.csvMode || "all";
  const csv = buildChampionCsv(groups, data.extraColumns, mode);
  const blob = new Blob(["\ufeff", csv], {
    type: "text/csv;charset=utf-8;",
  });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  const stamp = new Date()
    .toISOString()
    .replace(/[-:T]/g, "")
    .slice(0, 14);
  const modeSuffix =
    mode === "no_cpi" ? "_no_cpi" : mode === "cpi_only" ? "_cpi_only" : "";
  a.download = `lol_champions_${scope}${modeSuffix}_${stamp}.csv`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1500);
  const modeLabel =
    mode === "no_cpi"
      ? "без CPI"
      : mode === "cpi_only"
        ? "только CPI и чемпион"
        : "всё вместе";
  toast(`CSV скачан: ${groups.length} чемпионов (${modeLabel})`);
}

function renderChampionList(rows) {
  const page = state.championPage;
  const { agg, allGroups, groups, extraColumns, columns } = championListData(rows);
  page.visibleKeys = groups.map((g) => g.key);
  page.allGroupCount = allGroups.length;
  const sort = page.sort;

  const header =
    `<th class="champion-check-col"></th>` +
    columns
      .map((c) => {
        const active = sort.field === c.key;
        const arrow = active ? (sort.dir === "asc" ? " ↑" : " ↓") : "";
        const type = c.type === "bool" ? "number" : c.type;
        return `<th data-champion-sort="${c.key}" data-type="${type}">${c.label}${arrow}</th>`;
      })
      .join("");

  const body = groups
    .map((g) => {
      const checked = page.selected.has(g.key);
      const extraCells = extraColumns
        .map((col) => {
          const value = g.stats?.[col.key];
          if (col.type === "bool") {
            return `<td style="color:${pctColor(value)}">${fmtPct(value, 0)}</td>`;
          }
          if (col.key.includes("diff") || col.key === "cpi_team_context") {
            return `<td>${fmtSigned(value, statDigits(col.key))}</td>`;
          }
          return `<td>${fmt(value, statDigits(col.key))}</td>`;
        })
        .join("");
      return `
      <tr class="${checked ? "selected" : ""}" data-champion-open="${esc(g.key)}">
        <td class="champion-check-cell"><input type="checkbox" class="champion-check" ${checked ? "checked" : ""} aria-label="select champion"></td>
        <td><div class="stats-name"><img src="${championIcon(g.key)}" alt="">${esc(g.key)}</div></td>
        <td>${fmt(g.agg.total)}</td>
        <td style="color:${pctColor(g.agg.winrate)}">${fmtPct(g.agg.winrate, 0)}</td>
        <td style="color:${kdaColor(g.agg.kda)}">${fmt(g.agg.kda, 2)}</td>
        <td>${fmt(g.agg.score, 1)}</td>
        <td>${fmt(g.agg.cspm, 2)}</td>
        <td>${fmt(g.agg.vspm, 2)}</td>
        <td style="color:${pctColor(g.agg.kp)}">${fmtPct(g.agg.kp, 0)}</td>
        <td>${fmt(g.agg.damage, 0)}</td>
        <td>${fmt(g.agg.gpm, 0)}</td>
        ${extraCells}
      </tr>
    `;
    })
    .join("");

  return `
    ${championSummaryCards(agg)}
    <section class="card">
      <div class="card-head">
        <div>
          <div class="card-title">All champions</div>
          <div class="card-sub">${fmt(groups.length)} champions · ${extraColumns.length ? `${extraColumns.length} stats из датасета · ` : ""}клик по строке открывает детали</div>
        </div>
        <div class="champion-list-actions">
          <button id="championAllStats" class="btn ${page.allStats ? "btn-primary" : ""}" type="button" title="Показать все числовые статистики из датасета">
            ${page.allStats ? "Компактно" : "Все статистики"}
          </button>
          <input id="championSearch" class="input champion-search" placeholder="Поиск чемпиона..." value="${esc(page.search)}">
        </div>
      </div>
      <div class="download-bar champion-download-bar">
        <label class="check-label">
          <input type="checkbox" id="championSelectAll">
          <span>Выделить все отфильтрованные</span>
        </label>
        <span id="championSelectionCount" class="muted">${page.selected.size} выбрано</span>
        <span class="spacer"></span>
        <label class="select-label champion-csv-mode" title="Что включить в CSV: всё вместе (CPI + статистики), CSV без CPI или только имена чемпионов и CPI">
          <span>CSV</span>
          <select id="championCsvMode" class="input compact">
            <option value="all" ${(page.csvMode || "all") === "all" ? "selected" : ""}>Всё вместе</option>
            <option value="no_cpi" ${page.csvMode === "no_cpi" ? "selected" : ""}>Без CPI</option>
            <option value="cpi_only" ${page.csvMode === "cpi_only" ? "selected" : ""}>Только CPI + чемпион</option>
          </select>
        </label>
        <button id="championDownloadSelected" class="btn btn-primary" type="button" ${page.selected.size ? "" : "disabled"}>Скачать выбранные CSV</button>
        <button id="championDownloadFiltered" class="btn" type="button" ${groups.length ? "" : "disabled"}>Скачать отфильтрованные CSV</button>
        <button id="championDownloadAll" class="btn btn-ghost" type="button" ${allGroups.length ? "" : "disabled"}>Скачать все CSV</button>
      </div>
      <div class="champion-table-wrap">
        <table class="stats-table">
          <thead><tr>${header}</tr></thead>
          <tbody>${body || `<tr><td colspan="${columns.length + 1}" class="champion-empty">Нет данных за выбранный период</td></tr>`}</tbody>
        </table>
      </div>
    </section>
  `;
}

function renderChampionDetail(rows, champion) {
  const agg = aggregate(rows);
  const rowFilterBar = renderChampionRowFilterBar();
  const activeRowFilter = state.championPage.rowFilter;
  const isActiveRow = (type, key) =>
    activeRowFilter &&
    activeRowFilter.type === type &&
    activeRowFilter.key === key;
  const heroHtml = `
    <div class="champion-hero">
      <img src="${championIcon(champion)}" alt="">
      <div>
        <div class="champion-hero-name">${esc(champion)}</div>
        <div class="champion-hero-sub">${esc(championPeriodLabel())} · ${fmt(agg.total)} games · ${fmtPct(agg.winrate, 0)} WR · ${fmt(agg.kda, 2)} KDA</div>
      </div>
      <span class="spacer"></span>
      <button class="btn" data-champion-filter>Показать в истории</button>
    </div>
  `;

  if (!rows.length) {
    const emptyText = activeRowFilter
      ? `Нет матчей на ${esc(champion)} с этим фильтром за выбранный период.`
      : `Нет матчей на ${esc(champion)} за выбранный период.`;
    return `${heroHtml}${rowFilterBar}<div class="champion-empty">${emptyText}</div>`;
  }

  const chartTabs = [
    ["winrate", "Winrate"],
    ["kda", "KDA"],
    ["cspm", "CS / min"],
  ]
    .map(
      ([value, label]) =>
        `<button class="tab ${state.championPage.chart === value ? "active" : ""}" data-champion-chart="${value}">${label}</button>`
    )
    .join("");

  const matchups = groupBy(rows, (m) => m.lane_opponent)
    .filter((g) => g.key)
    .sort((a, b) => b.agg.total - a.agg.total);

  const runeMatchups = groupBy(rows, (m) => m.primary_rune).sort(
    (a, b) => b.agg.total - a.agg.total || b.agg.winrate - a.agg.winrate
  );
  const spellMatchups = groupBy(rows, summonerSpellKey).sort(
    (a, b) => b.agg.total - a.agg.total || b.agg.winrate - a.agg.winrate
  );

  const comboWinLossTitle = (g) =>
    `${fmt(g.agg.wins)}W - ${fmt(g.agg.losses)}L`;

  const runeRows = runeMatchups
    .map((g) => {
      const icon = runeIcon(g.key) || `<img src="${PLACEHOLDER}" alt="">`;
      const pick = (g.agg.total / rows.length) * 100;
      return `
      <tr class="drill-row ${isActiveRow("rune", g.key) ? "active-filter" : ""}" data-champion-drill="rune" data-drill-key="${esc(g.key)}" title="${esc(comboWinLossTitle(g))}. Нажмите, чтобы отфильтровать">
        <td><div class="name">${icon}${esc(g.key)}</div></td>
        <td>${fmt(g.agg.total)}</td>
        <td style="color:${pctColor(g.agg.winrate)}">${fmtPct(g.agg.winrate, 0)}</td>
        <td style="color:${kdaColor(g.agg.kda)}">${fmt(g.agg.kda, 2)}</td>
        <td>${fmt(g.agg.cspm, 2)}</td>
        <td>${fmtPct(pick, 0)}</td>
      </tr>
    `;
    })
    .join("");

  const spellRows = spellMatchups
    .map((g) => {
      const icons = g.key
        .split(" + ")
        .map((name) => spellIcon(name) || `<img src="${PLACEHOLDER}" alt="">`)
        .join("");
      const pick = (g.agg.total / rows.length) * 100;
      return `
      <tr class="drill-row ${isActiveRow("spells", g.key) ? "active-filter" : ""}" data-champion-drill="spells" data-drill-key="${esc(g.key)}" title="${esc(comboWinLossTitle(g))}. Нажмите, чтобы отфильтровать">
        <td><div class="name combo-name">${icons}<span>${esc(g.key)}</span></div></td>
        <td>${fmt(g.agg.total)}</td>
        <td style="color:${pctColor(g.agg.winrate)}">${fmtPct(g.agg.winrate, 0)}</td>
        <td style="color:${kdaColor(g.agg.kda)}">${fmt(g.agg.kda, 2)}</td>
        <td>${fmt(g.agg.cspm, 2)}</td>
        <td>${fmtPct(pick, 0)}</td>
      </tr>
    `;
    })
    .join("");

  const recent = rows
    .slice()
    .sort((a, b) => b.game_start_timestamp - a.game_start_timestamp)
    .slice(0, 30);

  const matchupRows = matchups
    .map(
      (g) => `
      <tr class="drill-row ${isActiveRow("opponent", g.key) ? "active-filter" : ""}" data-champion-drill="opponent" data-drill-key="${esc(g.key)}" title="Нажмите, чтобы отфильтровать">
        <td><div class="name"><img src="${championIcon(g.key)}" alt="">${esc(g.key)}</div></td>
        <td>${fmt(g.agg.total)}</td>
        <td style="color:${pctColor(g.agg.winrate)}">${fmtPct(g.agg.winrate, 0)}</td>
        <td style="color:${kdaColor(g.agg.kda)}">${fmt(g.agg.kda, 2)}</td>
        <td>${fmt(g.agg.cspm, 2)}</td>
        <td>${fmt(g.agg.vspm, 2)}</td>
      </tr>
    `
    )
    .join("");

  const matchRows = recent
    .map(
      (m) => `
      <tr>
        <td>${esc(shortDate(m.game_start_timestamp))}</td>
        <td class="${m.win ? "win" : "loss"}">${m.win ? "Win" : "Loss"}</td>
        <td>${fmt(m.kills)}/${fmt(m.deaths)}/${fmt(m.assists)} <span class="muted">${fmt(m.kda, 2)}</span></td>
        <td>${fmt(m.cspm, 1)}</td>
        <td style="color:${pctColor(m.kill_participation_pct)}">${fmtPct(m.kill_participation_pct, 0)}</td>
        <td>${fmt(m.score, 1)}</td>
        <td><div class="name"><img src="${championIcon(m.lane_opponent)}" alt="">${esc(m.lane_opponent || "—")}</div></td>
        <td>${esc(m.duration_formatted || fmtDuration(m.duration_seconds))}</td>
      </tr>
    `
    )
    .join("");

  return `
    ${heroHtml}
    ${rowFilterBar}

    ${championSummaryCards(agg)}

    <section class="card" style="margin-bottom:12px">
      <div class="card-head">
        <div>
          <div class="card-title">${esc(champion)} trend</div>
          <div class="card-sub" id="championChartSub">Последние матчи за период</div>
        </div>
        <div class="tabs">${chartTabs}</div>
      </div>
      <div class="champion-chart-wrap"><canvas id="championChart"></canvas></div>
    </section>

    <div class="champion-columns">
      <section class="card">
        <div class="card-head">
          <div>
            <div class="card-title">Runes</div>
            <div class="card-sub">Винрейт по основным рунам · клик по строке открывает детализацию</div>
          </div>
        </div>
        <div class="champion-table-wrap">
          <table class="compact-table">
            <thead><tr><th>Rune</th><th>Games</th><th>WR</th><th>KDA</th><th>CS/M</th><th>Pick</th></tr></thead>
            <tbody>${runeRows || `<tr><td colspan="6" class="champion-empty">Нет данных</td></tr>`}</tbody>
          </table>
        </div>
      </section>

      <section class="card">
        <div class="card-head">
          <div>
            <div class="card-title">Summoner spells</div>
            <div class="card-sub">Винрейт по связкам саммонер-спеллов · клик по строке открывает детализацию</div>
          </div>
        </div>
        <div class="champion-table-wrap">
          <table class="compact-table">
            <thead><tr><th>Spells</th><th>Games</th><th>WR</th><th>KDA</th><th>CS/M</th><th>Pick</th></tr></thead>
            <tbody>${spellRows || `<tr><td colspan="6" class="champion-empty">Нет данных</td></tr>`}</tbody>
          </table>
        </div>
      </section>
    </div>

    <div class="champion-columns">
      <section class="card">
        <div class="card-head">
          <div>
            <div class="card-title">Opponents</div>
            <div class="card-sub">Против кого играл на этом чемпионе · клик по строке открывает детализацию</div>
          </div>
        </div>
        <div class="champion-table-wrap">
          <table class="compact-table">
            <thead><tr><th>Opponent</th><th>Games</th><th>WR</th><th>KDA</th><th>CS/M</th><th>Vis/M</th></tr></thead>
            <tbody>${matchupRows || `<tr><td colspan="6" class="champion-empty">Нет данных</td></tr>`}</tbody>
          </table>
        </div>
      </section>

      <section class="card">
        <div class="card-head">
          <div>
            <div class="card-title">Recent matches</div>
            <div class="card-sub">Последние ${Math.min(30, rows.length)} игр на чемпионе</div>
          </div>
        </div>
        <div class="champion-table-wrap">
          <table class="compact-table">
            <thead><tr><th>Date</th><th>Result</th><th>KDA</th><th>CS/M</th><th>KP</th><th>CPI</th><th>Opponent</th><th>Time</th></tr></thead>
            <tbody>${matchRows}</tbody>
          </table>
        </div>
      </section>
    </div>
  `;
}

function renderChampionChart(rows) {
  if (!window.Chart) return;
  const canvas = $("#championChart");
  if (!canvas) return;
  if (state.championChart) {
    state.championChart.destroy();
    state.championChart = null;
  }

  const rowsAsc = rows
    .slice()
    .sort((a, b) => a.game_start_timestamp - b.game_start_timestamp)
    .slice(-80);
  const labels = rowsAsc.map((m) => shortDate(m.game_start_timestamp));
  const chart = state.championPage.chart;
  const theme = {
    accent: cssVar("--accent") || "#a06bff",
    purple: cssVar("--purple") || "#c084fc",
    green: cssVar("--green") || "#35d07f",
  };
  let values = [];
  let color = theme.accent;
  let digits = 0;
  let suffix = "";
  let min;
  let max;

  if (chart === "winrate") {
    values = rollingAvg(rowsAsc.map((m) => (m.win ? 100 : 0)), 10);
    color = theme.accent;
    min = 0;
    max = 100;
    suffix = "%";
    $("#championChartSub").textContent = "Скользящий winrate (10) · последние 80 игр";
  } else if (chart === "kda") {
    values = rollingAvg(rowsAsc.map((m) => m.kda), 10);
    color = theme.purple;
    digits = 2;
    $("#championChartSub").textContent = "Скользящее KDA (10) · последние 80 игр";
  } else {
    values = rollingAvg(rowsAsc.map((m) => m.cspm), 10);
    color = theme.green;
    digits = 1;
    $("#championChartSub").textContent = "Скользящий CS/min (10) · последние 80 игр";
  }

  const ctx = canvas.getContext("2d");
  const gradient = ctx.createLinearGradient(0, 0, 0, 240);
  gradient.addColorStop(0, hexToRgba(color, 0.33));
  gradient.addColorStop(1, hexToRgba(color, 0));

  state.championChart = new Chart(ctx, {
    type: "line",
    data: {
      labels,
      datasets: [
        {
          data: values,
          borderColor: color,
          backgroundColor: gradient,
          fill: true,
          borderWidth: 2,
          pointRadius: 0,
          tension: 0.3,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      interaction: { mode: "index", intersect: false },
      plugins: {
        legend: { display: false },
        tooltip: {
          backgroundColor: "#111923",
          borderColor: "#2b3a4e",
          borderWidth: 1,
          titleColor: "#e8eef7",
          bodyColor: "#c8d3e2",
          padding: 10,
          callbacks: {
            label: (item) =>
              `${fmt(item.parsed.y, digits)}${suffix}`,
          },
        },
      },
      scales: {
        x: {
          grid: { display: false },
          ticks: { color: "#637086", maxTicksLimit: 10, maxRotation: 0 },
        },
        y: {
          min,
          max,
          grid: { color: "rgba(36,48,65,0.55)" },
          ticks: {
            color: "#637086",
            callback: (v) => `${fmt(v, digits)}${suffix}`,
          },
        },
      },
    },
  });
}

/* ---------- Events ---------- */

function bindEvents() {
  $("#newExportBtn").addEventListener("click", openExportModal);
  $("#exportClose").addEventListener("click", closeExportModal);
  $("#expCancel").addEventListener("click", closeExportModal);
  $("#expSaveBtn").addEventListener("click", saveExportSettings);
  $("#expRunBtn").addEventListener("click", runExport);
  $("#expModeTabs").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-export-mode]");
    if (!btn) return;
    setExportMode(btn.dataset.exportMode);
  });
  $("#exportModal").addEventListener("click", (e) => {
    if (e.target.id === "exportModal") closeExportModal();
  });

  $("#scoreClose").addEventListener("click", () => {
    $("#scoreModal").classList.add("hidden");
  });
  $("#scoreModal").addEventListener("click", (e) => {
    if (e.target.id === "scoreModal") {
      $("#scoreModal").classList.add("hidden");
    }
  });
  $("#summary").addEventListener("click", (e) => {
    if (e.target.closest("[data-score-info]")) {
      $("#scoreModal").classList.remove("hidden");
    }
  });
  $("#telemetrySummary").addEventListener("click", (e) => {
    if (e.target.closest("[data-telemetry-info]")) {
      $("#telemetryInfoModal").classList.remove("hidden");
    }
  });
  $("#telemetryInfoClose").addEventListener("click", () => {
    $("#telemetryInfoModal").classList.add("hidden");
  });
  $("#telemetryInfoModal").addEventListener("click", (e) => {
    if (e.target.id === "telemetryInfoModal") {
      $("#telemetryInfoModal").classList.add("hidden");
    }
  });

  $("#paletteBtn").addEventListener("click", openPaletteModal);
  $("#paletteClose").addEventListener("click", () => {
    $("#paletteModal").classList.add("hidden");
  });
  $("#paletteModal").addEventListener("click", (e) => {
    if (e.target.id === "paletteModal") {
      $("#paletteModal").classList.add("hidden");
    }
  });
  $("#paletteOptions").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-palette]");
    if (!btn) return;
    if (btn.dataset.palette === "custom") {
      applyPalette("custom", $("#customAccent").value);
    } else {
      applyPalette(btn.dataset.palette);
    }
    renderPaletteOptions();
  });
  $("#applyCustomPalette").addEventListener("click", () => {
    applyPalette("custom", $("#customAccent").value);
    renderPaletteOptions();
  });

  $("#stopServerBtn").addEventListener("click", shutdownDashboard);
  $("#cpiExportBtn").addEventListener("click", openCpiExportModal);
  $("#cpiExportClose").addEventListener("click", closeCpiExportModal);
  $("#cpiExportCancel").addEventListener("click", closeCpiExportModal);
  $("#cpiExportModal").addEventListener("click", (e) => {
    if (e.target.id === "cpiExportModal") closeCpiExportModal();
  });
  $("#cpiScope").addEventListener("change", updateCpiDateVisibility);
  $("#cpiExportRun").addEventListener("click", runCpiExport);
  $("#cpiExplainClose").addEventListener("click", closeCpiExplanation);
  $("#cpiExplainModal").addEventListener("click", (e) => {
    if (e.target.id === "cpiExplainModal") closeCpiExplanation();
  });
  $("#copyCpiExplain").addEventListener("click", copyCpiExplanation);

  document.addEventListener("click", (e) => {
    if (e.target.closest("[data-open-champions]")) {
      e.preventDefault();
      openChampionPage();
    }
  });

  $("#championClose").addEventListener("click", closeChampionPage);
  $("#championToMatches").addEventListener("click", closeChampionPage);
  window.addEventListener("resize", () => {
    if (state.championPage.open) syncChampionTopOffset();
    renderFormPills(sidebarFormOutcomes);
  });
  $("#championBack").addEventListener("click", () => {
    state.championPage.champion = null;
    state.championPage.rowFilter = null;
    state.championPage.search = "";
    $("#championPage").scrollTop = 0;
    renderChampionPage();
  });
  $("#championPeriodTabs").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-champion-period]");
    if (!btn) return;
    state.championPage.period = btn.dataset.championPeriod;
    state.championPage.selected.clear();
    if (state.championPage.period === "custom") {
      const dates = state.matches
        .map((m) => m.date_key)
        .filter(Boolean)
        .sort();
      if (!state.championPage.start) state.championPage.start = dates[0] || "";
      if (!state.championPage.end) {
        state.championPage.end = dates[dates.length - 1] || "";
      }
    }
    renderChampionPage();
  });
  $("#championApplyRange").addEventListener("click", () => {
    state.championPage.start = $("#championStart").value;
    state.championPage.end = $("#championEnd").value;
    state.championPage.period = "custom";
    state.championPage.selected.clear();
    renderChampionPage();
  });
  $("#championPageBody").addEventListener("click", (e) => {
    const downloadBtn = e.target.closest(
      "#championDownloadSelected, #championDownloadFiltered, #championDownloadAll"
    );
    if (downloadBtn) {
      const scope =
        downloadBtn.id === "championDownloadSelected"
          ? "selected"
          : downloadBtn.id === "championDownloadFiltered"
            ? "filtered"
            : "all";
      downloadChampionCsv(scope);
      return;
    }
    if (e.target.closest(".champion-check, #championSelectAll, .champion-download-bar")) {
      return;
    }
    if (e.target.closest("#championAllStats")) {
      state.championPage.allStats = !state.championPage.allStats;
      state.championPage.sort = { field: "total", dir: "desc" };
      renderChampionPage();
      return;
    }
    const open = e.target.closest("[data-champion-open]");
    if (open) {
      state.championPage.champion = open.dataset.championOpen;
      state.championPage.rowFilter = null;
      state.championPage.search = "";
      state.championPage.sort = { field: "total", dir: "desc" };
      $("#championPage").scrollTop = 0;
      renderChampionPage();
      return;
    }
    const clearRowFilter = e.target.closest("[data-champion-clear-row-filter]");
    if (clearRowFilter) {
      state.championPage.rowFilter = null;
      renderChampionPage();
      return;
    }
    const drill = e.target.closest("[data-champion-drill]");
    if (drill) {
      state.championPage.rowFilter = {
        type: drill.dataset.championDrill,
        key: drill.dataset.drillKey,
      };
      $("#championPage").scrollTop = 0;
      renderChampionPage();
      return;
    }
    const sort = e.target.closest("[data-champion-sort]");
    if (sort) {
      const field = sort.dataset.championSort;
      if (state.championPage.sort.field === field) {
        state.championPage.sort.dir =
          state.championPage.sort.dir === "asc" ? "desc" : "asc";
      } else {
        state.championPage.sort = {
          field,
          dir: sort.dataset.type === "text" ? "asc" : "desc",
        };
      }
      renderChampionPage();
      return;
    }
    const chart = e.target.closest("[data-champion-chart]");
    if (chart) {
      state.championPage.chart = chart.dataset.championChart;
      renderChampionPage();
      return;
    }
    const filter = e.target.closest("[data-champion-filter]");
    if (filter) {
      const champion = state.championPage.champion;
      closeChampionPage();
      state.quick.champion = champion;
      state.lastN = 0;
      renderAll();
    }
  });
  $("#championPageBody").addEventListener("change", (e) => {
    const page = state.championPage;
    if (e.target.id === "championCsvMode") {
      page.csvMode = e.target.value;
      return;
    }
    if (e.target.id === "championSelectAll") {
      const checked = e.target.checked;
      for (const key of page.visibleKeys || []) {
        if (checked) page.selected.add(key);
        else page.selected.delete(key);
      }
      $$("#championPageBody .champion-check").forEach((chk) => {
        const row = chk.closest("[data-champion-open]");
        const key = row?.dataset.championOpen;
        chk.checked = Boolean(key && page.selected.has(key));
        row?.classList.toggle("selected", chk.checked);
      });
      updateChampionSelectionUI();
      return;
    }
    if (e.target.classList.contains("champion-check")) {
      const row = e.target.closest("[data-champion-open]");
      const key = row?.dataset.championOpen;
      if (!key) return;
      if (e.target.checked) page.selected.add(key);
      else page.selected.delete(key);
      row.classList.toggle("selected", e.target.checked);
      updateChampionSelectionUI();
    }
  });
  $("#championPageBody").addEventListener("input", (e) => {
    if (e.target.id !== "championSearch") return;
    state.championPage.search = e.target.value;
    clearTimeout(championSearchTimer);
    championSearchTimer = setTimeout(() => {
      renderChampionPage();
      const input = $("#championSearch");
      if (input) {
        input.focus();
        input.setSelectionRange(input.value.length, input.value.length);
      }
    }, 150);
  });

  $("#datasetSelect").addEventListener("change", (e) => {
    loadDataset(e.target.value);
  });

  $("#refreshBtn").addEventListener("click", () => {
    loadDatasets();
    toast("CSV перечитаны");
  });

  $("#filtersBtn").addEventListener("click", () => {
    const panel = $("#filterPanel");
    const willOpen = panel.classList.contains("hidden");
    $("#sortPanel").classList.add("hidden");
    panel.classList.toggle("hidden", !willOpen);
    if (willOpen) renderFilterPanel();
  });

  $("#sortsBtn").addEventListener("click", () => {
    const panel = $("#sortPanel");
    const willOpen = panel.classList.contains("hidden");
    $("#filterPanel").classList.add("hidden");
    panel.classList.toggle("hidden", !willOpen);
    if (willOpen) renderSortPanel();
  });

  $("#resetBtn").addEventListener("click", () => {
    state.filters = [];
    state.filterMode = "all";
    state.sorts = [{ field: "game_start_timestamp", dir: "desc" }];
    state.quick = { queue: "all", champion: null, role: null, opponent: null };
    state.search = "";
    state.lastN = 0;
    state.hideAfk = false;
    state.visibleCount = 80;
    $("#filterPanel").classList.add("hidden");
    $("#sortPanel").classList.add("hidden");
    renderAll();
  });

  $("#searchInput").addEventListener("input", (e) => {
    clearTimeout(state.searchTimer);
    state.searchTimer = setTimeout(() => {
      state.search = e.target.value.trim();
      state.visibleCount = 80;
      renderAll();
    }, 180);
  });

  $("#lastNSelect").addEventListener("change", (e) => {
    state.lastN = Number(e.target.value) || 0;
    state.visibleCount = 80;
    renderAll();
  });

  $("#hideAfk").addEventListener("change", (e) => {
    state.hideAfk = e.target.checked;
    state.visibleCount = 80;
    renderAll();
  });

  $("#queueTabs").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-queue]");
    if (!btn) return;
    toggleQuick("queue", btn.dataset.queue);
  });

  $("#chartTabs").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-chart]");
    if (!btn) return;
    state.chart = btn.dataset.chart;
    renderCharts(state.filtered);
  });

  $("#chartCpiTabs").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-cpi]");
    if (!btn) return;
    state.chartCpi = btn.dataset.cpi;
    renderCharts(state.filtered);
  });

  $("#chartTelemetryTabs").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-telemetry]");
    if (!btn) return;
    state.chartTelemetry = btn.dataset.telemetry;
    renderCharts(state.filtered);
  });

  $("#chartWindow").addEventListener("change", (e) => {
    const rawText = e.target.value.trim();
    const raw = Number(rawText);
    state.chartWindow =
      rawText !== "" && Number.isFinite(raw)
        ? Math.min(200, Math.max(2, Math.round(raw)))
        : state.chartWindow;
    e.target.value = String(state.chartWindow);
    renderCharts(state.filtered);
  });

  $("#chartSpan").addEventListener("change", (e) => {
    state.chartSpan = Number(e.target.value) || 0;
    renderCharts(state.filtered);
  });

  $("#statsTabs").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-stats]");
    if (!btn) return;
    state.statsTab = btn.dataset.stats;
    state.statsSort = { field: "total", dir: "desc" };
    renderStatsTable(state.filtered);
  });

  $("#statsTable").addEventListener("click", (e) => {
    const th = e.target.closest("th[data-sort]");
    if (th) {
      const field = th.dataset.sort;
      if (state.statsSort.field === field) {
        state.statsSort.dir = state.statsSort.dir === "asc" ? "desc" : "asc";
      } else {
        state.statsSort = { field, dir: th.dataset.type === "text" ? "asc" : "desc" };
      }
      renderStatsTable(state.filtered);
      return;
    }
    const tr = e.target.closest("tr[data-stat-key]");
    if (tr) {
      const tab = tr.dataset.statTab;
      const key = tr.dataset.statKey;
      if (tab === "champions") toggleQuick("champion", key);
      else if (tab === "roles") toggleQuick("role", key);
      else if (tab === "opponents") toggleQuick("opponent", key);
      else if (tab === "queues") toggleQuick("queue", key);
    }
  });

  $("#championPerformance").addEventListener("click", (e) => {
    const open = e.target.closest("[data-open-champion]");
    if (open) {
      e.stopPropagation();
      openChampionPage(open.dataset.openChampion);
      return;
    }
    const row = e.target.closest("[data-champion]");
    if (row) toggleQuick("champion", row.dataset.champion);
  });

  $("#rolePerformance").addEventListener("click", (e) => {
    const row = e.target.closest("[data-role]");
    if (row) toggleQuick("role", row.dataset.role);
  });

  $("#filterPanel").addEventListener("click", (e) => {
    if (e.target.closest("#addFilter")) {
      syncFiltersFromDom();
      state.filters.push({ field: "champion", op: "=", value: "" });
      renderFilterPanel();
      return;
    }
    if (e.target.closest("#applyFilters")) {
      syncFiltersFromDom();
      state.filters = state.filters.filter((f) => String(f.value ?? "") !== "");
      $("#filterPanel").classList.add("hidden");
      renderAll();
      return;
    }
    if (e.target.closest("#clearFilters")) {
      state.filters = [];
      renderFilterPanel();
      renderAll();
      return;
    }
    const remove = e.target.closest(".filter-remove");
    if (remove) {
      syncFiltersFromDom();
      const row = remove.closest(".query-row");
      state.filters.splice(Number(row.dataset.index), 1);
      renderFilterPanel();
    }
  });

  $("#filterPanel").addEventListener("change", (e) => {
    if (e.target.matches(".filter-field")) {
      syncFiltersFromDom();
      const row = e.target.closest(".query-row");
      const index = Number(row.dataset.index);
      const field = state.filters[index].field;
      const def = fieldDef(field);
      state.filters[index].op = opOptions(def.type)[0][0];
      state.filters[index].value = "";
      renderFilterPanel();
    } else if (e.target.matches("#filterMode")) {
      state.filterMode = e.target.value;
    }
  });

  $("#sortPanel").addEventListener("click", (e) => {
    if (e.target.closest("#addSort")) {
      syncSortsFromDom();
      if (state.sorts.length < 4) {
        state.sorts.push({ field: "kda", dir: "desc" });
        renderSortPanel();
      } else {
        toast("Максимум 4 сортировки", true);
      }
      return;
    }
    if (e.target.closest("#applySorts")) {
      syncSortsFromDom();
      $("#sortPanel").classList.add("hidden");
      renderAll();
      return;
    }
    if (e.target.closest("#clearSorts")) {
      state.sorts = [{ field: "game_start_timestamp", dir: "desc" }];
      renderSortPanel();
      renderAll();
      return;
    }
    const remove = e.target.closest(".sort-remove");
    if (remove) {
      syncSortsFromDom();
      const row = remove.closest(".query-row");
      state.sorts.splice(Number(row.dataset.index), 1);
      if (!state.sorts.length) {
        state.sorts = [{ field: "game_start_timestamp", dir: "desc" }];
      }
      renderSortPanel();
    }
  });

  $("#matchList").addEventListener("click", (e) => {
    if (e.target.closest("#showMore")) {
      state.visibleCount += 80;
      renderMatchList(state.filtered);
      return;
    }
    const check = e.target.closest(".match-check");
    if (check) {
      e.stopPropagation();
      const row = check.closest(".match-row");
      toggleSelection(row.dataset.id, check.checked);
      row.classList.toggle("selected", check.checked);
      return;
    }
    const row = e.target.closest(".match-row");
    if (!row) return;
    const id = row.dataset.id;
    if (state.expanded.has(id)) state.expanded.delete(id);
    else state.expanded.add(id);
    renderMatchList(state.filtered);
  });

  $("#selectAll").addEventListener("change", (e) => {
    setAllSelected(e.target.checked);
  });

  $("#downloadFormat").addEventListener("change", (e) => {
    state.downloadFormat = e.target.value;
  });

  $("#downloadSelected").addEventListener("click", () => {
    downloadMatches(Array.from(state.selected), "lol_selected");
  });

  $("#downloadFiltered").addEventListener("click", () => {
    downloadMatches(state.filtered.map((m) => m.match_id), "lol_filtered");
  });

  $("#downloadAll").addEventListener("click", () => {
    downloadMatches(null, "lol_all");
  });

  $("#downloadRangeBtn").addEventListener("click", () => {
    const start = $("#downloadStartDate").value;
    const end = $("#downloadEndDate").value;
    if (!start || !end) {
      toast("Выберите обе даты периода", true);
      return;
    }
    if (start > end) {
      toast("Дата начала периода позже даты окончания", true);
      return;
    }
    downloadMatches(null, `lol_range_${start}_${end}`, {
      start_date: start,
      end_date: end,
    });
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      if (state.championPage.open) {
        closeChampionPage();
        return;
      }
      if (!$("#scoreModal").classList.contains("hidden")) {
        $("#scoreModal").classList.add("hidden");
        return;
      }
      if (!$("#telemetryInfoModal").classList.contains("hidden")) {
        $("#telemetryInfoModal").classList.add("hidden");
        return;
      }
      if (!$("#exportModal").classList.contains("hidden")) {
        closeExportModal();
        return;
      }
      if (!$("#paletteModal").classList.contains("hidden")) {
        $("#paletteModal").classList.add("hidden");
        return;
      }
      if (!$("#cpiExplainModal").classList.contains("hidden")) {
        closeCpiExplanation();
        return;
      }
      if (!$("#cpiExportModal").classList.contains("hidden")) {
        closeCpiExportModal();
        return;
      }
      $("#filterPanel").classList.add("hidden");
      $("#sortPanel").classList.add("hidden");
    }
  });
}

/* ---------- Init ---------- */

function init() {
  initPalette();
  if (window.Chart) {
    Chart.defaults.color = "#8d9aad";
    Chart.defaults.borderColor = "rgba(36,48,65,0.7)";
    Chart.defaults.font.family =
      'Inter, "Segoe UI", system-ui, -apple-system, BlinkMacSystemFont, sans-serif';
  }
  bindEvents();
  if (window.ResizeObserver) {
    const rankCard = $("#rankCard");
    const observer = new ResizeObserver(() => {
      const el = $("#formPills");
      const width = el ? el.clientWidth : 0;
      if (width && width !== sidebarFormWidth) {
        renderFormPills(sidebarFormOutcomes);
      }
    });
    observer.observe(rankCard);
  }
  loadDatasets();
}

init();
