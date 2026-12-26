"""Tests for the MPSZ notation parser."""

import re

import pytest

from pymdownx_mahjong.parser import (
    MahjongParser,
    MeldSource,
    MeldType,
    ParseError,
    Tile,
    parse_hand,
)


class TestTile:
    def test_tile_properties(self):
        tile = Tile(suit="m", number=1)
        assert tile.notation == "1m"
        assert tile.display_name == "1 Man"

    def test_tile_honor(self):
        tile = Tile(suit="z", number=1)
        assert tile.display_name == "Ton"

    def test_tile_red_dora(self):
        tile = Tile(suit="m", number=0)
        assert tile.display_name == "Red 5 Man"


class TestMahjongParser:
    def test_parse_multiple_suits(self):
        parser = MahjongParser()
        tiles = parser.parse_tiles("123m456p789s")

        assert len(tiles) == 9
        assert tiles[0].suit == "m"
        assert tiles[3].suit == "p"
        assert tiles[6].suit == "s"

    def test_parse_honors(self):
        parser = MahjongParser()
        tiles = parser.parse_tiles("1234567z")

        assert len(tiles) == 7
        assert tiles[0].display_name == "Ton"
        assert tiles[3].display_name == "Pei"
        assert tiles[6].display_name == "Chun"

    def test_parse_red_dora(self):
        parser = MahjongParser()
        tiles = parser.parse_tiles("0m0p0s")

        assert len(tiles) == 3
        assert all(t.number == 0 for t in tiles)

    def test_parse_full_hand(self):
        hand = parse_hand("123m456p789s11222z")

        assert len(hand.closed_tiles) == 14
        suits = {t.suit for t in hand.closed_tiles}
        assert suits == {"m", "p", "s", "z"}

    def test_parse_with_separators(self):
        parser = MahjongParser()
        assert len(parser.parse_tiles("123m 456p_789s")) == 9

    def test_parse_chi_meld(self):
        hand = parse_hand("123m (456p<)")

        assert len(hand.closed_tiles) == 3
        assert len(hand.melds) == 1
        meld = hand.melds[0]
        assert meld.meld_type == MeldType.CHI
        assert meld.source == MeldSource.LEFT

    def test_parse_pon_meld(self):
        hand = parse_hand("123m (111p^)")

        meld = hand.melds[0]
        assert meld.meld_type == MeldType.PON
        assert meld.source == MeldSource.ACROSS

    def test_parse_closed_kan(self):
        hand = parse_hand("123m [1111z]")

        meld = hand.melds[0]
        assert meld.meld_type == MeldType.KAN_CLOSED
        assert not meld.is_open
        assert len(meld.tiles) == 4

    def test_closed_kan_with_source_rejected(self):
        with pytest.raises(ParseError, match="Closed kan cannot have source marker"):
            MahjongParser().parse("[1111z<]")

    def test_parse_open_kan(self):
        hand = parse_hand("123m (1111z>)")

        meld = hand.melds[0]
        assert meld.meld_type == MeldType.KAN_OPEN
        assert meld.is_open
        assert meld.source == MeldSource.RIGHT

    @pytest.mark.parametrize(
        ("notation", "rotated"),
        [
            ("(123m<)", [True, False, False]),
            ("(111z<)", [True, False, False]),
            ("(111z^)", [False, True, False]),
            ("(111z>)", [False, False, True]),
            ("(1111z<)", [True, False, False, False]),
            ("(1111z^)", [False, True, False, False]),
            ("(1111z>)", [False, False, False, True]),
        ],
    )
    def test_called_tile_is_rotated_on_the_side_it_came_from(self, notation, rotated):
        meld = parse_hand(notation).melds[0]

        assert [tile.is_rotated for tile in meld.tiles] == rotated

    def test_parse_added_kan_left(self):
        hand = parse_hand("123m (111+1z<)")

        meld = hand.melds[0]
        assert meld.meld_type == MeldType.KAN_ADDED
        assert meld.source == MeldSource.LEFT
        assert meld.tiles[0].is_rotated is True
        assert meld.tiles[1].is_rotated is False
        assert meld.tiles[3].is_rotated is True
        assert meld.tiles[3].is_added is True

    def test_parse_added_kan_across(self):
        hand = parse_hand("123m (555+5p^)")

        meld = hand.melds[0]
        assert meld.meld_type == MeldType.KAN_ADDED
        assert meld.tiles[1].is_rotated is True
        assert meld.tiles[3].is_added is True

    def test_parse_added_kan_right(self):
        hand = parse_hand("123m (999+9s>)")

        meld = hand.melds[0]
        assert meld.meld_type == MeldType.KAN_ADDED
        assert meld.tiles[2].is_rotated is True
        assert meld.tiles[3].is_added is True

    def test_parse_multiple_melds(self):
        hand = parse_hand("11z (123m<) (555p^) [7777z]")

        assert len(hand.closed_tiles) == 2
        assert len(hand.melds) == 3

    def test_invalid_honor_number(self):
        with pytest.raises(ParseError, match="Invalid tile: 8z"):
            MahjongParser().parse("8z")

    def test_sequence_vs_triplet_detection(self):
        parser = MahjongParser()

        hand = parser.parse("123m (234p<)")
        assert hand.melds[0].meld_type == MeldType.CHI

        hand = parser.parse("123m (222p<)")
        assert hand.melds[0].meld_type == MeldType.PON


class TestMeldValidation:
    @pytest.mark.parametrize(
        ("notation", "message"),
        [
            ("(124m<)", "Meld must be a sequence or 3 identical tiles"),
            ("(123z<)", "Meld must be a sequence or 3 identical tiles"),
            ("(5678m^)", "Kan must be 4 identical tiles"),
            ("(123m^)", "Chi can only be called from the left"),
            ("(123m>)", "Chi can only be called from the left"),
            ("(111+1m)", "Added kan requires a source marker"),
            ("[111+1m]", "Closed kan cannot be an added kan"),
            ("(11+1m<)", "Added kan must have 4 tiles"),
            ("[111m]", "Closed meld must be a kan of 4 tiles"),
            ("[1234m]", "Kan must be 4 identical tiles"),
            ("(12m<)", "Invalid meld size: 2 tiles"),
            ("(111m]", "Mismatched brackets in meld: (111m]"),
            ("[1111m)", "Mismatched brackets in meld: [1111m)"),
            ("(111+m<)", "Added kan notation requires digit after '+': (111+m<)"),
            ("(888z<)", "Invalid tile: 8z"),
        ],
    )
    def test_invalid_meld_rejected(self, notation, message):
        with pytest.raises(ParseError, match=re.escape(f"{message}")):
            MahjongParser().parse(notation)

    @pytest.mark.parametrize(
        ("notation", "shown"), [("123m (456p", "(456p"), ("[1111m", "[1111m"), ("123m 456p)", "123m456p)")]
    )
    def test_unclosed_bracket_rejected(self, notation, shown):
        with pytest.raises(ParseError, match=re.escape(f"Mismatched brackets in meld: {shown}")):
            MahjongParser().parse(notation)

    def test_face_down_tiles_not_allowed_in_meld(self):
        with pytest.raises(ParseError, match=re.escape("Invalid tile notation: (XXXz<)")):
            MahjongParser().parse("(XXXz<)")

    @pytest.mark.parametrize(
        ("notation", "meld_type"),
        [
            ("(123m<)", MeldType.CHI),
            ("(406p<)", MeldType.CHI),
            ("(123m)", MeldType.CHI),
            ("(505s^)", MeldType.PON),
            ("(5550m>)", MeldType.KAN_OPEN),
            ("[0555p]", MeldType.KAN_CLOSED),
            ("(555+0m^)", MeldType.KAN_ADDED),
        ],
    )
    def test_valid_meld_accepted(self, notation, meld_type):
        assert MahjongParser().parse(notation).melds[0].meld_type == meld_type


class TestFaceDownSuit:
    @pytest.mark.parametrize("suit", ["m", "p", "s"])
    def test_face_down_rejected_outside_z_suit(self, suit):
        with pytest.raises(ParseError, match=f"Invalid tile: X{suit}"):
            MahjongParser().parse_tiles(f"X{suit}")

    def test_face_down_rejected_outside_z_suit_in_discards(self):
        with pytest.raises(ParseError, match="Invalid tile: Xm"):
            MahjongParser().parse_discards("rXm")

    def test_face_down_keeps_discard_markers(self):
        tile = MahjongParser().parse_discards("rXz")[0]
        assert tile.is_back is True
        assert tile.is_rotated is True


class TestHandProperties:
    def test_hand_properties(self):
        hand = parse_hand("123m456p11z (789s<) [2222z]")
        assert len(hand.melds) == 2
        assert len(hand.all_tiles) == 15

    def test_hand_with_draw_tile(self):
        hand = parse_hand("123m456p789s1112z")
        hand.draw_tile = Tile(suit="z", number=2)
        assert len(hand.all_tiles) == 14
        assert hand.all_tiles[-1].notation == "2z"


class TestTileCountValidation:
    def test_five_of_same_tile_raises_error(self):
        with pytest.raises(ParseError, match="1m appears 5 times"):
            MahjongParser().parse("11111m")

    def test_closed_tiles_and_meld_counted_together(self):
        with pytest.raises(ParseError, match="1m appears 6 times"):
            MahjongParser().parse("111m (111m<)")

    def test_red_five_counts_as_five(self):
        # A red 5 replaces one of the four 5s
        with pytest.raises(ParseError, match=r"5m appears 5 times \(max 4, including red 5s\)"):
            MahjongParser().parse("55550m")

    def test_four_fives_including_red_allowed(self):
        hand = parse_hand("5550m")
        assert len(hand.closed_tiles) == 4

    def test_red_fives_in_melds_counted(self):
        with pytest.raises(ParseError, match="5p appears 5 times"):
            MahjongParser().parse("55p (505p<)")

    def test_five_red_dora_raises_error(self):
        with pytest.raises(ParseError, match="5m appears 5 times"):
            MahjongParser().parse("00000m")

    def test_validate_checks_hand_changed_after_parse(self):
        parser = MahjongParser()
        hand = parser.parse("1111m")
        hand.draw_tile = Tile(suit="m", number=1)
        with pytest.raises(ParseError, match="1m appears 5 times"):
            parser.validate(hand)

    def test_multiple_violations_reports_all(self):
        with pytest.raises(ParseError) as exc_info:
            MahjongParser().parse("11111m22222p")
        error_msg = str(exc_info.value)
        assert "1m appears 5 times" in error_msg
        assert "2p appears 5 times" in error_msg

    def test_valid_hand_with_kan(self):
        hand = parse_hand("123m456p [1111z]")
        assert len(hand.melds) == 1


class TestDiscards:
    def test_plain_discards(self):
        tiles = MahjongParser().parse_discards("19m 4z")
        assert [t.notation for t in tiles] == ["1m", "9m", "4z"]
        assert not any(t.is_rotated or t.is_tsumogiri or t.is_called for t in tiles)

    def test_markers(self):
        one, riichi = MahjongParser().parse_discards("1r9m")
        tsumogiri_riichi, called = MahjongParser().parse_discards("rt5p c7z")
        assert not one.is_rotated
        assert riichi.notation == "9m"
        assert riichi.is_rotated
        assert tsumogiri_riichi.notation == "5p"
        assert tsumogiri_riichi.is_rotated
        assert tsumogiri_riichi.is_tsumogiri
        assert called.notation == "7z"
        assert called.is_called
        assert not called.is_rotated

    def test_discards_after_riichi_are_tsumogiri(self):
        tiles = MahjongParser().parse_discards("1m 2m r3m 4m t5m c6m")

        assert [t.is_tsumogiri for t in tiles] == [False, False, False, True, True, True]
        assert tiles[5].is_called

    def test_riichi_tile_keeps_its_own_marker(self):
        plain, tsumogiri = MahjongParser().parse_discards("r3m"), MahjongParser().parse_discards("rt3m")

        assert not plain[0].is_tsumogiri
        assert tsumogiri[0].is_tsumogiri

    @pytest.mark.parametrize("notation", ["r1m r2m", "r1m 3m r2m", "r1m rc2m"])
    def test_second_riichi_rejected(self, notation):
        with pytest.raises(ParseError, match="More than one riichi tile: 1m, 2m"):
            MahjongParser().parse_discards(notation)

    def test_discard_after_a_called_riichi_tile_may_be_sideways(self):
        tiles = MahjongParser().parse_discards("5p rc6m rt4s 5z")

        assert [t.is_rotated for t in tiles] == [False, True, True, False]

    def test_no_riichi_no_change(self):
        tiles = MahjongParser().parse_discards("1m t2m 3m")

        assert [t.is_tsumogiri for t in tiles] == [False, True, False]

    @pytest.mark.parametrize("notation", ["5mr", "rm", "r", "5m t"])
    def test_dangling_marker(self, notation):
        with pytest.raises(ParseError, match="Invalid tile notation"):
            MahjongParser().parse_discards(notation)

    @pytest.mark.parametrize("notation", ["1r9m", "t5p", "c7z"])
    def test_markers_rejected_outside_discards(self, notation):
        with pytest.raises(ParseError, match="Invalid tile notation"):
            MahjongParser().parse_tiles(notation)
        with pytest.raises(ParseError, match="Invalid tile notation"):
            parse_hand(notation)

    def test_discards_count_toward_tile_limit(self):
        parser = MahjongParser()
        hand = parser.parse("5555m")
        hand.discards = parser.parse_discards("0m")
        with pytest.raises(ParseError, match=r"5m appears 5 times \(max 4, including red 5s\)"):
            parser.validate(hand)


class TestBareNumbers:
    """Bare numbers aren't face-down tiles: digits with no suit are a likely forgotten suit."""

    @pytest.mark.parametrize("notation", ["13", "11", "10 (777z<)", "13|", "1 3"])
    def test_bare_number_rejected_with_hint(self, notation):
        with pytest.raises(ParseError, match=r"Invalid tile notation: 1[013] \(did you forget a suit\?\)"):
            parse_hand(notation)

    def test_meld_does_not_join_digits_to_a_later_suit(self):
        with pytest.raises(ParseError, match=r"Invalid tile notation: 12 \(did you forget a suit\?\)"):
            parse_hand("12(345p<)3m")

    def test_closed_tiles_on_both_sides_of_a_meld(self):
        hand = parse_hand("12m (345p<) 3m")

        assert [t.notation for t in hand.closed_tiles] == ["1m", "2m", "3m"]

    def test_absurdly_long_number_is_a_parse_error(self):
        with pytest.raises(ParseError, match="Invalid tile notation"):
            parse_hand("1" * 5000)

    def test_back_notation_still_works(self):
        hand = parse_hand("XXX123z")

        assert [t.is_back for t in hand.closed_tiles] == [True, True, True, False, False, False]
