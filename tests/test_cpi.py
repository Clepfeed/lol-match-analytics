"""Unit tests for CPI in dashboard/app.py."""

import unittest

import pandas as pd

from dashboard.app import (
    attach_cpi_columns,
    build_cpi_explanation,
    calculate_match_cpi,
)


def make_row(**overrides):
    row = {
        "duration_seconds": 1800,
        "queue_id": 420,
        "position": "BOTTOM",
        "kills": 5,
        "deaths": 3,
        "assists": 5,
        "kill_participation_pct": 50,
        "cspm": 7.0,
        "gpm": 430,
        "team_damage_pct": 25,
        "team_gold_pct": 24,
        "damage_to_champions": 20000,
        "damage_to_turrets": 5000,
        "damage_taken_pct": 18,
        "damage_self_mitigated": 15000,
        "time_ccing_others": 20,
        "gold_diff_at_15": 0,
        "cs_diff_at_15": 0,
        "level_diff_at_15": 0,
        "support_gold_diff_at_15": 0,
        "jungle_gold_diff_at_15": 0,
        "bottom_gold_diff_at_15": 0,
        "team_gold_diff_at_15": 0,
        "deaths_at_15": 0,
        "deaths_by_enemy_jungler_at_15": 0,
        "first_death_seconds": 900,
        "first_blood_victim": False,
        "gold_unspent_at_death_avg": 300,
        "deaths_before_objective_60s": 0,
        "solo_deaths": 0,
        "isolated_deaths": 0,
        "bounties_given": 0,
        "vision_score": 30,
        "wards_cleared": 5,
        "control_wards_bought": 2,
        "turret_plates_taken": 0,
        "opp_turret_plates_taken": 0,
        "reached_31m": False,
        "first_tower_kill": False,
        "first_tower_assist": False,
    }
    row.update(overrides)
    return row


def strong_row(**overrides):
    base = dict(
        kills=11,
        deaths=1,
        assists=9,
        kill_participation_pct=75,
        cspm=9.2,
        gpm=540,
        team_damage_pct=35,
        team_gold_pct=28,
        damage_to_champions=48000,
        damage_to_turrets=15000,
        damage_taken_pct=20,
        damage_self_mitigated=22000,
        time_ccing_others=60,
        gold_diff_at_15=1200,
        cs_diff_at_15=40,
        level_diff_at_15=2,
        support_gold_diff_at_15=500,
        jungle_gold_diff_at_15=500,
        team_gold_diff_at_15=4000,
        first_death_seconds=900,
        gold_unspent_at_death_avg=100,
        vision_score=60,
        wards_cleared=15,
        control_wards_bought=8,
        turret_plates_taken=12,
        opp_turret_plates_taken=2,
        first_tower_kill=True,
        first_tower_assist=True,
    )
    base.update(overrides)
    return make_row(**base)


def weak_row(**overrides):
    base = dict(
        kills=1,
        deaths=8,
        assists=2,
        kill_participation_pct=20,
        cspm=4.0,
        gpm=300,
        team_damage_pct=10,
        team_gold_pct=20,
        damage_to_champions=5000,
        damage_to_turrets=500,
        damage_taken_pct=22,
        damage_self_mitigated=5000,
        time_ccing_others=5,
        gold_diff_at_15=-800,
        cs_diff_at_15=-30,
        level_diff_at_15=-2,
        support_gold_diff_at_15=-600,
        jungle_gold_diff_at_15=-600,
        team_gold_diff_at_15=3000,
        deaths_at_15=3,
        first_death_seconds=120,
        first_blood_victim=True,
        gold_unspent_at_death_avg=700,
        vision_score=5,
        wards_cleared=0,
        control_wards_bought=0,
        turret_plates_taken=0,
        opp_turret_plates_taken=8,
    )
    base.update(overrides)
    return make_row(**base)


class CpiTests(unittest.TestCase):
    def test_old_csv_without_new_columns_still_works(self):
        row = make_row()
        # Explicitly ensure newer CPI columns are absent.
        for key in (
            "opp_kills_on_teammates_at_15",
            "team_bounties_presence_pct",
            "team_kill_bounties_total",
            "bounties_collected",
            "team_objective_bounties_total",
            "voidgrubs_team_at_31",
            "voidgrubs_enemy_at_31",
            "inhibs_team_at_31",
            "inhibs_enemy_at_31",
        ):
            row.pop(key, None)

        result = calculate_match_cpi(row)
        self.assertIsNotNone(result.get("score"))
        self.assertIsNone(result.get("reason"))
        self.assertEqual(result["modifiers"]["bounty_adj"], 0.0)

        df = attach_cpi_columns(pd.DataFrame([row]))
        self.assertIn("cpi_bounty_adj", df.columns)
        self.assertEqual(df.iloc[0]["cpi_bounty_adj"], 0.0)

    def test_bounty_presence_and_personal_bounties_affect_combat(self):
        base = calculate_match_cpi(make_row())
        high_presence = calculate_match_cpi(
            make_row(
                team_kill_bounties_total=1200,
                team_bounties_presence_pct=90,
            )
        )
        low_presence = calculate_match_cpi(
            make_row(
                team_kill_bounties_total=1200,
                team_bounties_presence_pct=10,
            )
        )
        personal = calculate_match_cpi(make_row(bounties_collected=800))
        zero_team_bounties = calculate_match_cpi(
            make_row(
                team_kill_bounties_total=0,
                team_bounties_presence_pct=100,
            )
        )

        base_c = base["pillars"]["C_combat"]
        self.assertGreater(high_presence["pillars"]["C_combat"], base_c)
        self.assertLess(low_presence["pillars"]["C_combat"], base_c)
        self.assertGreater(personal["pillars"]["C_combat"], base_c)
        self.assertEqual(
            zero_team_bounties["pillars"]["C_combat"], base_c
        )
        self.assertEqual(
            zero_team_bounties["modifiers"]["bounty_adj"], 0.0
        )
        self.assertGreater(high_presence["modifiers"]["bounty_adj"], 0)
        self.assertLess(low_presence["modifiers"]["bounty_adj"], 0)
        self.assertGreater(personal["modifiers"]["bounty_adj"], 0)

    def test_team_context_penalty_skipped_for_high_base_cpi(self):
        strong = calculate_match_cpi(strong_row())
        self.assertGreaterEqual(strong["score"], 58.0)
        self.assertEqual(strong["modifiers"]["team_context_adj"], 0.0)

        weak = calculate_match_cpi(weak_row())
        self.assertLess(weak["score"], 58.0)
        self.assertLess(weak["modifiers"]["team_context_adj"], 0.0)

    def test_e_reset_is_death_weighted(self):
        one_death = calculate_match_cpi(
            make_row(deaths=1, gold_unspent_at_death_avg=700)
        )
        five_deaths = calculate_match_cpi(
            make_row(deaths=5, gold_unspent_at_death_avg=700)
        )
        zero_deaths = calculate_match_cpi(
            make_row(deaths=0, gold_unspent_at_death_avg=700)
        )

        # One death only partially applies the unspent-gold penalty.
        self.assertGreater(
            one_death["pillars"]["E_economy"],
            five_deaths["pillars"]["E_economy"],
        )
        # Zero deaths keeps the full 92.0 e_reset baseline.
        self.assertGreater(
            zero_deaths["pillars"]["E_economy"],
            one_death["pillars"]["E_economy"],
        )

    def test_explanation_mentions_current_cpi_features(self):
        row = attach_cpi_columns(pd.DataFrame([make_row()])).iloc[0].to_dict()
        text = build_cpi_explanation([row])
        self.assertIn("CPI (Composite Performance Index)", text)
        self.assertNotIn("v2.0", text)
        self.assertIn("DPM 0.42", text)
        self.assertIn("баунти", text)
        self.assertIn("base CPI < 58", text)


if __name__ == "__main__":
    unittest.main()
