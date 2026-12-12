"""RDS 分组十六进制的拆包和组包。

作曲台接受三种分组长度：

- 16 个十六进制字符：四块信息字，校验由台内现算
- 28 个字符：每块 4 位信息字加 3 位校验字
- 32 个字符：每块信息字后面跟 4 位，低 10 位是校验字

以 FE 开头、又不是 16 字符的，先按 UECP 帧外壳拆。短帧加上转义之后
可能刚好是 28 或 32 个字符，不能只凭长度把它当成四块。
UECP 外壳对不上、又正好是分组长度时，再退回四块解析。
节目识别元素会折成一组空白节目名的 0A。
空格、冒号和 0x 前缀会先剥掉。
"""

from __future__ import annotations

from ribwave.domain.af_codes import describe, frame_af, rejects
from ribwave.domain.charset import text_from_word, word_from_text
from ribwave.domain.clock_group import clock_words, read_clock
from ribwave.domain.crc16 import RdsCheckword
from ribwave.domain.models import BlockReport, RdsGroup, Reason
from ribwave.domain.pty_names import pty_name
from ribwave.domain.radiotext import read_radiotext, text_fields
from ribwave.domain.uecp_frame import MEC_PI, UecpError, parse_frame


class CodecError(Exception):
    def __init__(self, code: str, text: str, extra: dict | None = None) -> None:
        super().__init__(text)
        self.code = code
        self.text = text
        self.extra = extra or {}


def normalize_hex(text: str) -> str:
    raw = (text or "").replace("0x", "").replace("0X", "")
    kept: list[str] = []
    for char in raw:
        if char in " \t\r\n,;:_-/":
            continue
        kept.append(char.upper())
    return "".join(kept)


class GroupCodec:
    def __init__(self) -> None:
        self.check = RdsCheckword()

    def parse(self, text: str) -> RdsGroup:
        normalized = normalize_hex(text)
        if not normalized:
            raise CodecError("HEX_GARBAGE", "报文是空的")
        if any(char not in "0123456789ABCDEF" for char in normalized):
            raise CodecError("HEX_GARBAGE", "十六进制里有读不断的字符", {"normalized": normalized})
        if len(normalized) == 16:
            return self._parse_rds(normalized)
        if normalized.startswith("FE"):
            try:
                return self._parse_uecp(normalized)
            except CodecError as exc:
                if len(normalized) in (28, 32) and exc.code != "UECP_CRC":
                    return self._parse_rds(normalized)
                raise
        if len(normalized) in (28, 32):
            return self._parse_rds(normalized)
        if len(normalized) < 16:
            raise CodecError("SHORT_GROUP", "不足四块，组不起来", {"normalized": normalized})
        raise CodecError("HEX_GARBAGE", "长度对不上四块，也不是 UECP 帧", {"normalized": normalized})

    def render(self, group: RdsGroup) -> str:
        parts = [f"{info:04X}{check:03X}" for info, check in zip(group.blocks, group.checks)]
        return "".join(parts)

    def corrupt_check(self, rendered: str, index: int = 3, mask: int = 0x1) -> str:
        normalized = normalize_hex(rendered)
        if len(normalized) != 28:
            raise CodecError("HEX_GARBAGE", "只能改写 28 位自带校验的报文")
        start = index * 7
        info = normalized[start : start + 4]
        check = int(normalized[start + 4 : start + 7], 16) ^ (mask & 0x3FF)
        chunk = f"{info}{check:03X}"
        return normalized[:start] + chunk + normalized[start + 7 :]

    def build(
        self,
        pi: int,
        group_type: int,
        version: str,
        tp: int,
        pty: int,
        aux: int,
        block_c: int,
        block_d: int,
    ) -> RdsGroup:
        if version not in ("A", "B"):
            raise CodecError("HEX_GARBAGE", "组型版本只能是 A 或 B")
        if version == "B":
            block_c = pi & 0xFFFF
        ver_bit = 0 if version == "A" else 1
        block_b = (
            ((group_type & 0x0F) << 12)
            | (ver_bit << 11)
            | ((tp & 1) << 10)
            | ((pty & 0x1F) << 5)
            | (aux & 0x1F)
        )
        words = (pi & 0xFFFF, block_b & 0xFFFF, block_c & 0xFFFF, block_d & 0xFFFF)
        checks = tuple(self.check.checkword(words[index], self.check.block_name(index, version)) for index in range(4))
        return self._assemble(words, checks, "computed", None)

    def build_type0(
        self,
        pi: int,
        version: str,
        tp: int,
        pty: int,
        ta: int,
        music: int,
        di: int,
        address: int,
        af_pair: tuple[int, int] | None,
        chars: str,
    ) -> RdsGroup:
        aux = ((ta & 1) << 4) | ((music & 1) << 3) | ((di & 1) << 2) | (address & 0x03)
        if version == "A":
            if af_pair is None:
                left, right = 224, 205
            else:
                left, right = af_pair
            block_c = ((left & 0xFF) << 8) | (right & 0xFF)
        else:
            block_c = pi & 0xFFFF
        block_d = word_from_text(chars)
        return self.build(pi, 0, version, tp, pty, aux, block_c, block_d)

    def build_text(self, pi: int, version: str, tp: int, pty: int, ab_flag: int, address: int, chars: str) -> RdsGroup:
        fields = text_fields(version, ab_flag, address, chars)
        block_c = pi if fields["block_c"] is None else fields["block_c"]
        return self.build(pi, 2, version, tp, pty, fields["aux"], block_c, fields["block_d"])

    def build_clock(
        self,
        pi: int,
        tp: int,
        pty: int,
        mjd: int,
        hour: int,
        minute: int,
        offset_sign: int,
        half_hours: int,
    ) -> RdsGroup:
        aux, block_c, block_d = clock_words(mjd, hour, minute, offset_sign, half_hours)
        return self.build(pi, 4, "A", tp, pty, aux, block_c, block_d)

    def interpret(self, group: RdsGroup) -> dict:
        reasons: list[Reason] = []
        for report in group.reports:
            if report.clash:
                reasons.append(Reason("AB_CLASH", f"{report.name} 块综合征落在另一组型的偏移上"))
            elif not report.ok:
                hint = ""
                if report.error_bit is not None:
                    hint = f"，高位起第 {report.error_bit + 1} 位像是翻转了"
                reasons.append(Reason("CRC_FAIL", f"{report.name} 块校验字对不上偏移{hint}"))
        if group.pi == 0:
            reasons.append(Reason("PI_BLANK", "节目识别码是空的"))
        if group.version == "B" and group.blocks[2] != (group.pi & 0xFFFF):
            reasons.append(Reason("AB_CLASH", "B 组第三块不是节目识别回声"))

        af: list[dict] = []
        af_view = None
        ps_address: int | None = None
        ps_pair = ""
        ta = music = di = None
        if group.group_type == 0:
            ta = (group.aux >> 4) & 1
            music = (group.aux >> 3) & 1
            di = (group.aux >> 2) & 1
            ps_address = group.aux & 0x03
            ps_pair, clean = text_from_word(group.blocks[3])
            if not clean:
                reasons.append(Reason("PS_BROKEN", "节目名这段有台内基本集不收的字节"))
                ps_pair = ""
            if group.version == "A":
                left = (group.blocks[2] >> 8) & 0xFF
                right = group.blocks[2] & 0xFF
                af = [describe(left), describe(right)]
                for item in af:
                    if not item["legal"]:
                        reasons.append(Reason("AF_RANGE", f"交替频率码 {item['code']} 不在调频带规则内"))
                af_view = frame_af([left, right])
                for event in af_view["events"]:
                    if event.get("kind") == "illegal" and not any(
                        item["code"] == event.get("code") and not item["legal"] for item in af
                    ):
                        reasons.append(Reason("AF_RANGE", str(event["label"])))
                for item in rejects(af_view["events"]):
                    reasons.append(Reason("AF_TRUNC", str(item["label"])))

        radio = read_radiotext(group)
        if radio is not None and not radio["clean"]:
            reasons.append(Reason("TEXT_BROKEN", "电台文本里有台内基本集不收的字节"))
        clock = read_clock(group)
        if clock is not None and not clock["ok"]:
            reasons.append(Reason("CLOCK_BAD", str(clock.get("text") or "时钟读不断")))

        return {
            "reasons": _dedup(reasons),
            "af": af,
            "af_state": af_view,
            "ps_address": ps_address,
            "ps_pair": ps_pair,
            "ta": ta,
            "music": music,
            "di": di,
            "radiotext": radio,
            "clock": clock,
            "pty_name": pty_name(group.pty),
        }

    def _parse_rds(self, normalized: str) -> RdsGroup:
        if len(normalized) == 16:
            words = tuple(int(normalized[index : index + 4], 16) for index in range(0, 16, 4))
            version = "B" if (words[1] >> 11) & 1 else "A"
            checks = tuple(
                self.check.checkword(words[index], self.check.block_name(index, version)) for index in range(4)
            )
            return self._assemble(words, checks, "computed", None)
        if len(normalized) == 28:
            words_list: list[int] = []
            checks_list: list[int] = []
            for index in range(4):
                chunk = normalized[index * 7 : (index + 1) * 7]
                words_list.append(int(chunk[:4], 16))
                checks_list.append(int(chunk[4:], 16))
            return self._assemble(tuple(words_list), tuple(checks_list), "attached", None)
        words16: list[int] = []
        checks16: list[int] = []
        for index in range(4):
            chunk = normalized[index * 8 : (index + 1) * 8]
            words16.append(int(chunk[:4], 16))
            checks16.append(int(chunk[4:], 16) & 0x3FF)
        return self._assemble(tuple(words16), tuple(checks16), "attached", None)

    def _parse_uecp(self, normalized: str) -> RdsGroup:
        try:
            raw = bytes.fromhex(normalized)
        except ValueError as exc:
            raise CodecError("HEX_GARBAGE", "UECP 十六进制读不断") from exc
        try:
            view = parse_frame(raw)
        except UecpError as exc:
            raise CodecError(exc.code, exc.text, exc.extra) from exc
        if view.get("mec") != MEC_PI or "pi" not in view:
            raise CodecError("UECP_MEC", "这版台子只把节目识别元素折成分组", {"uecp": view})
        group = self.build_type0(
            pi=int(view["pi"]),
            version="A",
            tp=0,
            pty=0,
            ta=0,
            music=1,
            di=0,
            address=0,
            af_pair=(224, 205),
            chars="  ",
        )
        group.uecp = view
        group.crc_mode = "computed"
        return group

    def _assemble(
        self,
        words: tuple[int, int, int, int],
        checks: tuple[int, int, int, int],
        crc_mode: str,
        uecp: dict | None,
    ) -> RdsGroup:
        block_b = words[1]
        version = "B" if (block_b >> 11) & 1 else "A"
        reports: list[BlockReport] = []
        for index in range(4):
            name = self.check.block_name(index, version)
            judged = self.check.judge(words[index], checks[index], name, version, index)
            reports.append(
                BlockReport(
                    name=judged.name,
                    info=judged.info,
                    check=judged.check,
                    syndrome=judged.syndrome,
                    expected=judged.expected,
                    ok=judged.ok,
                    error_bit=judged.error_bit,
                    clash=judged.clash,
                )
            )
        return RdsGroup(
            pi=words[0] & 0xFFFF,
            group_type=(block_b >> 12) & 0x0F,
            version=version,
            tp=(block_b >> 10) & 1,
            pty=(block_b >> 5) & 0x1F,
            aux=block_b & 0x1F,
            blocks=tuple(word & 0xFFFF for word in words),
            checks=tuple(check & 0x3FF for check in checks),
            crc_mode=crc_mode,
            reports=tuple(reports),
            uecp=uecp,
        )


def _dedup(reasons: list[Reason]) -> list[Reason]:
    seen: set[tuple[str, str]] = set()
    kept: list[Reason] = []
    for reason in reasons:
        key = (reason.code, reason.text)
        if key in seen:
            continue
        seen.add(key)
        kept.append(reason)
    return kept
