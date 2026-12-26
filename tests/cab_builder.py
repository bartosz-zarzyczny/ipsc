"""Buduje w pamięci mały plik .cab (bez kompresji) z syntetycznymi danymi WinMSS."""
import struct

XML = "<xml xmlns:z='#RowsetSchema'>\n{}\n</xml>\n"


def _rows(*rows: str) -> bytes:
    return XML.format("\n".join(f"<z:row {row}/>" for row in rows)).encode("utf-8")


def winmss_files() -> dict[str, bytes]:
    """Komplet plików: jeden tor i jeden zawodnik."""
    return {
        "THEMATCH.XML": _rows("MatchName='Testowe zawody L2' MatchDt='2026-01-15' MatchLevel='1'"),
        "MEMBER.XML": _rows("MemberId='1' Firstname='Jan' Lastname='Testowy' Female='False'"),
        "ENROLLED.XML": _rows("MemberId='1' CompId='1' DivId='1' CatId='0' IsDisq='False'"),
        "STAGE.XML": _rows("StageId='1' StageName='Tor 1' MaxPoints='60'"),
        "SCORE.XML": _rows("MemberId='1' StageId='1' ScoreA='12' ShootTime='10' FinalScore='60'"),
    }


def build_cab(files: dict[str, bytes]) -> bytes:
    """Jeden folder, typ kompresji 0 (bez kompresji), bez sum kontrolnych."""
    header_size, folder_size = 36, 8
    entries, offset = b"", 0
    for name, content in files.items():
        entries += struct.pack("<IIHHHH", len(content), offset, 0, 0x5A21, 0, 0x20)
        entries += name.encode("ascii") + b"\0"
        offset += len(content)

    payload = b"".join(files.values())
    blocks, count = b"", 0
    for start in range(0, len(payload), 32768):
        chunk = payload[start:start + 32768]
        blocks += struct.pack("<IHH", 0, len(chunk), len(chunk)) + chunk
        count += 1

    data_offset = header_size + folder_size + len(entries)
    total = data_offset + len(blocks)
    header = struct.pack(
        "<4sIIIIIBBHHHHH", b"MSCF", 0, total, 0, header_size + folder_size, 0,
        3, 1, 1, len(files), 0, 0, 0,
    )
    folder = struct.pack("<IHH", data_offset, count, 0)
    return header + folder + entries + blocks
