import pytest

from ribwave.domain.clock_group import date_to_mjd, mjd_to_date, read_clock
from ribwave.domain.crc16 import RdsCheckword, UecpCrc16
from ribwave.domain.group_codec import GroupCodec
from ribwave.domain.uecp_frame import UecpError, build_frame, parse_frame


def test_syndrome_matches_offset_and_single_bit():
    check = RdsCheckword()
    block = check.encode_block(0xC201, "A")
    assert check.syndrome(block) == check.offset_for("A")
    flipped = block ^ 0x1
    assert check.error_bit(flipped, check.offset_for("A")) == 25
    assert len(check.bit_table()) == 26


def test_version_b_uses_c_prime_and_pi_echo():
    codec = GroupCodec()
    group = codec.build_type0(0xB812, "B", 0, 9, 0, 1, 0, 0, None, "XM")
    assert group.blocks[2] == 0xB812
    assert group.reports[2].name == "C'"
    assert all(item.ok for item in group.reports)
    parsed = codec.parse(codec.render(group))
    assert parsed.version == "B"
    assert codec.interpret(parsed)["ps_pair"] == "XM"
    assert codec.interpret(parsed)["reasons"] == []


def test_type0_roundtrip_af_and_ps():
    codec = GroupCodec()
    group = codec.build_type0(0xC201, "A", 1, 10, 0, 1, 0, 0, (227, 5), "JI")
    parsed = codec.parse(codec.render(group))
    reading = codec.interpret(parsed)
    assert parsed.group_code == "0A"
    assert reading["ps_pair"] == "JI"
    assert reading["af"][0]["code"] == 227
    assert reading["af"][1]["mhz"] == 88.0
    assert reading["reasons"] == []
    info_only = "".join(f"{word:04X}" for word in group.blocks)
    computed = codec.parse(info_only)
    assert computed.crc_mode == "computed"
    assert all(item.ok for item in computed.reports)


def test_ab_clash_when_block3_uses_other_offset():
    codec = GroupCodec()
    check = RdsCheckword()
    group = codec.build_type0(0xC201, "A", 1, 10, 0, 1, 0, 1, (205, 205), "AN")
    checks = list(group.checks)
    checks[2] = check.checkword(group.blocks[2], "C'")
    rendered = "".join(f"{info:04X}{chk:03X}" for info, chk in zip(group.blocks, checks))
    parsed = codec.parse(rendered)
    codes = [reason.code for reason in codec.interpret(parsed)["reasons"]]
    assert "AB_CLASH" in codes


def test_af_out_of_range_and_clock_roundtrip():
    codec = GroupCodec()
    bad = codec.build_type0(0xC201, "A", 1, 10, 0, 1, 0, 0, (206, 5), "JI")
    assert any(reason.code == "AF_RANGE" for reason in codec.interpret(bad)["reasons"])
    assert mjd_to_date(40587) == (1970, 1, 1)
    assert mjd_to_date(51544) == (2000, 1, 1)
    mjd = date_to_mjd(2026, 12, 9)
    clock_group = codec.build_clock(0xC201, 1, 10, mjd, 8, 12, 1, 16)
    clock = read_clock(clock_group)
    assert clock["ok"] is True
    assert (clock["year"], clock["month"], clock["day"]) == (2026, 12, 9)
    assert clock["hour"] == 8 and clock["minute"] == 12
    assert clock["half_hours"] == 16


def test_uecp_pi_frame_roundtrip_and_bad_crc():
    raw = build_frame(0x00FE, 4, 0x01, 0, 0, bytes((0xC2, 0x01)))
    assert 0xFD in raw
    view = parse_frame(raw)
    assert view["pi"] == 0xC201
    group = GroupCodec().parse(raw.hex())
    assert group.pi == 0xC201
    assert group.uecp["crc_ok"] is True
    broken = bytearray(build_frame(0x0007, 3, 0x01, 0, 1, bytes((0xC2, 0x01))))
    broken[-2] ^= 0x0F
    if broken[-2] in (0xFD, 0xFE, 0xFF):
        broken[-2] = 0x11
    with pytest.raises(UecpError) as caught:
        parse_frame(bytes(broken))
    assert caught.value.code == "UECP_CRC"
    assert UecpCrc16().compute(b"") == 0xFFFF
