# -*- coding: utf-8 -*-
"""수면 기록 CSV를 정제하고 요약·그래프로 보여 주는 프로그램."""

import argparse
import csv
from datetime import date
import math
from pathlib import Path
import sys

import config


def _경로_기준(경로):
    """상대 경로를 현재 작업 폴더가 아니라 프로젝트 폴더 기준으로 해석한다."""
    경로 = Path(경로)
    if not 경로.is_absolute():
        경로 = Path(__file__).resolve().parent / 경로
    return 경로


def 읽기(경로, 설정=None):
    """CSV 파일을 읽어 사전 목록으로 돌려준다."""
    경로 = _경로_기준(경로)
    with 경로.open(encoding="utf-8-sig", newline="") as 파일:
        reader = csv.DictReader(파일)
        if not reader.fieldnames:
            raise ValueError(f"CSV 머리글이 없습니다: {경로}")
        if 설정 is not None:
            필요한_열 = (
                설정["날짜열"],
                설정["분류열"],
                설정["수치열"],
            )
            빠진_열 = [열 for 열 in 필요한_열 if 열 not in reader.fieldnames]
            if 빠진_열:
                raise ValueError(
                    f"CSV에 필요한 열이 없습니다: {', '.join(빠진_열)}"
                )
        return list(reader)


def _수면_구간_시간(원값):
    """HH:MM~HH:MM 형식의 수면 시간을 시간 단위로 계산한다."""
    시작_끝 = 원값.split("~")
    if len(시작_끝) != 2:
        raise ValueError("시작과 종료 시각을 확인하세요")

    시작_분 = _시각_분(시작_끝[0].strip())
    종료_분 = _시각_분(시작_끝[1].strip())
    분 = (종료_분 - 시작_분) % (24 * 60)
    if 분 == 0:
        raise ValueError("시작과 종료 시각이 같습니다")
    return 분 / 60


def _시각_분(문자열):
    """엄격한 HH:MM 시각을 하루의 분 값으로 바꾼다."""
    부분 = 문자열.split(":")
    if (
        len(부분) != 2
        or any(len(값) != 2 or not 값.isascii() or not 값.isdigit() for 값 in 부분)
    ):
        raise ValueError("시각은 HH:MM 형식이어야 합니다")
    시, 분 = (int(값) for 값 in 부분)
    if 시 > 23 or 분 > 59:
        raise ValueError("시각 범위가 올바르지 않습니다")
    return 시 * 60 + 분


def _수치_변환(원값, 설정):
    """숫자 또는 허용된 시간 구간을 수치와 오류 유형으로 바꾼다."""
    if 설정.get("구간허용", False) and "~" in 원값:
        try:
            return _수면_구간_시간(원값), None
        except ValueError:
            return None, "시간 형식이 올바르지 않음"

    try:
        값 = float(원값)
    except ValueError:
        return None, "숫자가 아님"
    if not math.isfinite(값):
        return None, "숫자가 아님"
    return 값, None


def _날짜_올바른가(날짜):
    """YYYY-MM-DD 형식이며 실제로 존재하는 날짜인지 확인한다."""
    if len(날짜) != 10 or 날짜[4] != "-" or 날짜[7] != "-":
        return False
    try:
        date.fromisoformat(날짜)
    except ValueError:
        return False
    return True


def 정제(행들, 설정):
    """잘못된 행을 세고, (날짜, 분류, 수치) 목록으로 바꾼다."""
    남김 = []
    버림 = {
        "수치가 비어 있음": 0,
        "숫자가 아님": 0,
        "시간 형식이 올바르지 않음": 0,
        "범위 밖": 0,
        "날짜가 올바르지 않음": 0,
        "분류가 비어 있음": 0,
    }

    for 행 in 행들:
        날짜 = (행.get(설정["날짜열"]) or "").strip()
        분류 = (행.get(설정["분류열"]) or "").strip()
        원값 = (행.get(설정["수치열"]) or "").strip()

        if not 원값:
            버림["수치가 비어 있음"] += 1
            continue
        if not 분류:
            버림["분류가 비어 있음"] += 1
            continue
        if not _날짜_올바른가(날짜):
            버림["날짜가 올바르지 않음"] += 1
            continue

        값, 오류 = _수치_변환(원값, 설정)
        if 오류 is not None:
            버림[오류] += 1
            continue
        if 값 < 0 or 값 > 설정["최댓값"]:
            버림["범위 밖"] += 1
            continue

        남김.append((날짜, 분류, 값))

    return 남김, 버림


def 집계하기(남김):
    """분류별 통계, 날짜별 합계, 전체 평균을 계산한다."""
    분류별 = {}
    날짜별 = {}
    전체합 = 0.0

    for 날짜, 분류, 값 in 남김:
        통계 = 분류별.setdefault(
            분류, {"합계": 0.0, "건수": 0, "최댓값": 값}
        )
        통계["합계"] += 값
        통계["건수"] += 1
        통계["최댓값"] = max(통계["최댓값"], 값)
        날짜별[날짜] = 날짜별.get(날짜, 0.0) + 값
        전체합 += 값

    return {
        "분류별": 분류별,
        "날짜별": dict(sorted(날짜별.items())),
        "전체합": 전체합,
        "전체평균": 전체합 / len(남김) if 남김 else 0.0,
        "일평균": sum(날짜별.values()) / len(날짜별) if 날짜별 else 0.0,
    }


def _표시_수치(값):
    """정수처럼 보이는 수치는 소수점 없이 출력한다."""
    숫자 = float(값)
    if 숫자.is_integer():
        return format(int(숫자), ",")
    return format(숫자, ",.1f")


def 분석하고_출력하기(남김, 설정):
    """분류별 합계·건수·최댓값과 평균을 화면에 출력한다."""
    통계 = 집계하기(남김)
    단위 = 설정["단위"]

    print()
    print("[분류별 합계]")
    for 분류, 값 in sorted(
        통계["분류별"].items(), key=lambda 항목: -항목[1]["합계"]
    ):
        print(f"  {분류:<12} {_표시_수치(값['합계']):>10} {단위}")

    print()
    print("[분류별 건수]")
    for 분류, 값 in sorted(
        통계["분류별"].items(), key=lambda 항목: -항목[1]["건수"]
    ):
        print(f"  {분류:<12} {값['건수']:>10,} 건")

    print()
    print("[분류별 최댓값]")
    for 분류, 값 in sorted(
        통계["분류별"].items(), key=lambda 항목: -항목[1]["최댓값"]
    ):
        print(f"  {분류:<12} {_표시_수치(값['최댓값']):>10} {단위}")

    print()
    if 남김:
        print(
            f"기록 평균: {_표시_수치(통계['전체평균'])} {단위} "
            f"(총 {len(남김)}건)"
        )
        print(
            f"하루 평균: {_표시_수치(통계['일평균'])} {단위} "
            f"({len(통계['날짜별'])}일)"
        )
    else:
        print("분석할 행이 없습니다.")


def _그래프_그리기(canvas, 날짜별):
    """Canvas에 날짜별 수면 합계와 8시간 참고선을 그린다."""
    canvas.delete("all")
    너비 = max(canvas.winfo_width(), 760)
    높이 = max(canvas.winfo_height(), 280)
    왼쪽, 오른쪽, 위, 아래 = 52, 너비 - 18, 30, 높이 - 42
    그래프_너비 = 오른쪽 - 왼쪽
    그래프_높이 = 아래 - 위
    날짜들 = list(날짜별)

    if not 날짜들:
        canvas.create_text(
            너비 / 2, 높이 / 2, text="표시할 수면 기록이 없습니다."
        )
        return

    최대 = max(8.0, max(날짜별.values()))
    눈금 = max(8, math.ceil(최대 / 4) * 4)
    for 값 in range(0, 눈금 + 1, 4):
        y = 아래 - 값 / 눈금 * 그래프_높이
        canvas.create_line(왼쪽, y, 오른쪽, y, fill="#e5e7eb")
        canvas.create_text(왼쪽 - 8, y, text=str(값), anchor="e", fill="#4b5563")

    기준_y = 아래 - 8 / 눈금 * 그래프_높이
    canvas.create_line(
        왼쪽, 기준_y, 오른쪽, 기준_y, fill="#d65a4a", dash=(5, 3)
    )
    canvas.create_text(
        오른쪽 - 2,
        기준_y - 10,
        text="8시간 참고선",
        anchor="e",
        fill="#b23b32",
    )

    간격 = 그래프_너비 / len(날짜들)
    막대_너비 = max(2, min(18, 간격 * 0.68))
    for 순번, 날짜 in enumerate(날짜들):
        합계 = 날짜별[날짜]
        중심_x = 왼쪽 + 간격 * (순번 + 0.5)
        막대_높이 = 합계 / 눈금 * 그래프_높이
        canvas.create_rectangle(
            중심_x - 막대_너비 / 2,
            아래 - 막대_높이,
            중심_x + 막대_너비 / 2,
            아래,
            fill="#5986c5",
            outline="",
        )
        표시_간격 = max(1, len(날짜들) // 10)
        if 순번 % 표시_간격 == 0 or 순번 == len(날짜들) - 1:
            canvas.create_text(
                중심_x,
                아래 + 15,
                text=날짜[5:],
                anchor="n",
                fill="#4b5563",
            )


def 창_띄우기(남김, 설정):
    """요약, 날짜별 그래프, 정제된 기록을 Tk 창에 표시한다."""
    try:
        import tkinter as tk
        from tkinter import ttk
    except ImportError as 오류:
        raise RuntimeError("Tkinter가 포함된 Python을 사용해야 합니다.") from 오류

    try:
        root = tk.Tk()
    except tk.TclError as 오류:
        raise RuntimeError(f"분석 창을 열 수 없습니다: {오류}") from 오류

    통계 = 집계하기(남김)
    root.title(f"{설정['이름']} 분석")
    root.geometry("980x720")
    root.minsize(760, 560)

    바깥 = ttk.Frame(root, padding=16)
    바깥.pack(fill="both", expand=True)
    ttk.Label(
        바깥, text=f"{설정['이름']} 분석", font=("맑은 고딕", 18, "bold")
    ).pack(anchor="w")
    ttk.Label(
        바깥,
        text=(
            f"정상 기록 {len(남김)}건 · "
            f"하루 평균 {_표시_수치(통계['일평균'])} {설정['단위']} · "
            f"기록 평균 {_표시_수치(통계['전체평균'])} {설정['단위']}"
        ),
    ).pack(anchor="w", pady=(4, 12))

    if 통계["분류별"]:
        분류_요약 = "   |   ".join(
            f"{분류}: {_표시_수치(값['합계'])} {설정['단위']} / {값['건수']}건"
            for 분류, 값 in sorted(통계["분류별"].items())
        )
    else:
        분류_요약 = "표시할 분류별 기록이 없습니다."
    ttk.Label(바깥, text=분류_요약, wraplength=920).pack(anchor="w", pady=(0, 8))

    ttk.Label(바깥, text="날짜별 수면 시간").pack(anchor="w")
    그래프 = tk.Canvas(
        바깥, height=280, background="white", highlightthickness=1,
        highlightbackground="#d1d5db",
    )
    그래프.pack(fill="x", pady=(4, 12))
    _그래프_그리기(그래프, 통계["날짜별"])
    그래프.bind(
        "<Configure>",
        lambda event: _그래프_그리기(event.widget, 통계["날짜별"]),
    )

    ttk.Label(바깥, text="정제된 기록").pack(anchor="w")
    표_영역 = ttk.Frame(바깥)
    표_영역.pack(fill="both", expand=True, pady=(4, 0))
    표 = ttk.Treeview(
        표_영역, columns=("날짜", "구분", "시간"), show="headings", height=10
    )
    표.heading("날짜", text="날짜")
    표.heading("구분", text="구분")
    표.heading("시간", text=f"시간 ({설정['단위']})")
    표.column("날짜", width=140, anchor="center")
    표.column("구분", width=120, anchor="center")
    표.column("시간", width=120, anchor="e")
    스크롤 = ttk.Scrollbar(표_영역, orient="vertical", command=표.yview)
    표.configure(yscrollcommand=스크롤.set)
    표.pack(side="left", fill="both", expand=True)
    스크롤.pack(side="right", fill="y")
    for 날짜, 분류, 값 in 남김:
        표.insert("", "end", values=(날짜, 분류, _표시_수치(값)))

    root.mainloop()


def main(argv=None):
    """명령행 인수를 읽고 GUI 또는 텍스트 요약을 실행한다."""
    parser = argparse.ArgumentParser(description="수면 기록 CSV 분석")
    parser.add_argument(
        "csv_path", nargs="?", help="분석할 CSV 경로 (생략하면 설정 파일의 경로)"
    )
    parser.add_argument(
        "--no-gui", action="store_true", help="창 대신 텍스트 결과를 출력"
    )
    args = parser.parse_args(argv)
    설정 = config.설정()
    경로 = args.csv_path or 설정["파일"]

    try:
        행들 = 읽기(경로, 설정)
        print(f"=== {설정['이름']} 분석 ===")
        print(f"읽은 행 수: {len(행들)}")
        남김, 버림 = 정제(행들, 설정)
        print(f"분석할 행 수: {len(남김)}")
        print(
            f"버린 행 수: {sum(버림.values())}  ("
            + " · ".join(f"{이름} {개수}" for 이름, 개수 in 버림.items())
            + ")"
        )
        if args.no_gui:
            분석하고_출력하기(남김, 설정)
        else:
            창_띄우기(남김, 설정)
    except (OSError, csv.Error, UnicodeError, ValueError, RuntimeError) as 오류:
        print(f"오류: {오류}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
