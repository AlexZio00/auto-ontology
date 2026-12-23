# SPDX-License-Identifier: Apache-2.0

"""Harder Korean questions over ``korean_bare`` (see ``bare_variant.sql``).

The database has no comments and several romanized tables, and the questions
are written the way people type: short forms, typos, missing spaces, spoken
amounts, and things the data does not hold.

``split`` keeps the score honest. ``dev`` questions are the ones to look at
while changing the engine; ``test`` questions are only scored, never used to
decide a change.

Extra keys next to those of ``questions.py``:

``alt_sql``       other readings that are just as right
``before``        the question asked first in the same conversation
``unanswerable``  the data cannot answer it: right means no SQL is given
"""

from __future__ import annotations

_OK = "ord_stat NOT IN ('취소', '반품')"
_AREA = "split_part(c.addr, ' ', 1)"


def _q(split: str, tags: str, question: str, gold: str | None, *alt: str, **extra):
    entry = {
        "split": split,
        "tags": tags.split(),
        "question": question,
        "gold_sql": gold,
        "alt_sql": list(alt),
    }
    if gold is None:
        entry["unanswerable"] = True
    return entry | extra


QUESTIONS: list[dict] = [
    # fmt: off
    # -- romanized names, no comments ---------------------------------------
    _q(
        "dev",
        "romanized",
        "반품 접수가 제일 많았던 달은 언제야?",
        "SELECT to_char(jeopsu_ilja,'YYYY-MM') FROM tb_banpum GROUP BY 1 ORDER BY count(*) DESC LIMIT 1",
        "SELECT extract(month from jeopsu_ilja) FROM tb_banpum GROUP BY 1 ORDER BY count(*) DESC LIMIT 1",
    ),
    _q(
        "dev",
        "romanized",
        "오배송 때문에 환불해준 돈 다 합치면 얼마?",
        "SELECT sum(hwanbul_geumaek) FROM tb_banpum WHERE sayu_cd='03'",
    ),
    _q(
        "dev",
        "romanized",
        "물류팀 직원들 평균 연봉 알려줘",
        "SELECT avg(yeonbong) FROM tb_jikwon WHERE buseo_nm='물류팀'",
    ),
    _q(
        "dev",
        "romanized date_char8",
        "올해 8월에 매입한 총 금액은?",
        "SELECT sum(maeip_geumaek) FROM tb_maeip WHERE maeip_ilja LIKE '202608%'",
    ),
    _q(
        "dev",
        "romanized common_code",
        "이천 창고에 재고 제일 많은 상품 이름이 뭐야?",
        "SELECT i.item_nm FROM tb_jaego j JOIN tb_item i ON i.item_cd=j.sangpum_cd WHERE changgo_cd='WH01' ORDER BY jaego_suryang DESC LIMIT 1",
    ),
    _q(
        "dev",
        "romanized date_dot",
        "2026년 9월에 출고된 것 중에 한진택배 건수",
        "SELECT count(*) FROM tb_baesong WHERE chulgo_ilja LIKE '2026.09%' AND taekbaesa='한진택배'",
    ),
    _q(
        "test",
        "romanized",
        "직급별 인원수 좀 뽑아줘",
        "SELECT jikgeup, count(*) FROM tb_jikwon GROUP BY 1",
    ),
    _q(
        "test",
        "romanized",
        "제일 오래 근무한 직원 이름은?",
        "SELECT seongmyeong FROM tb_jikwon ORDER BY ipsa_ilja LIMIT 1",
    ),
    _q(
        "test",
        "romanized common_code",
        "배송 늦어서 반품된 게 총 몇 건이지",
        "SELECT count(*) FROM tb_banpum WHERE sayu_cd='04'",
    ),
    _q(
        "test",
        "romanized",
        "안전재고 밑으로 떨어진 상품이 몇 종류야?",
        "SELECT count(DISTINCT sangpum_cd) FROM tb_jaego WHERE jaego_suryang<anjeon_suryang",
        "SELECT count(*) FROM tb_jaego WHERE jaego_suryang<anjeon_suryang",
    ),
    _q(
        "test",
        "romanized company_form",
        "한결식품에서 작년에 사들인 수량 총합",
        "SELECT sum(maeip_suryang) FROM tb_maeip WHERE georaecheo_cd='G0001' AND maeip_ilja LIKE '2025%'",
    ),
    _q(
        "test",
        "romanized date_dot",
        "작년 12월에 배송 완료된 건 몇 개야?",
        "SELECT count(*) FROM tb_baesong WHERE wallyo_ilja LIKE '2025.12%'",
    ),
    # -- abbreviated English names, no comments ------------------------------
    _q(
        "dev",
        "abbrev",
        "면세 품목 중에 제일 비싼 거 이름",
        "SELECT item_nm FROM tb_item WHERE tax_gb='2' ORDER BY sale_prc DESC LIMIT 1",
    ),
    _q(
        "dev",
        "abbrev",
        "할인을 제일 많이 해준 채널이 어디야? 할인금액 합계 기준으로",
        "SELECT chnl_cd FROM tb_ord_m GROUP BY 1 ORDER BY sum(dc_amt) DESC LIMIT 1",
    ),
    _q(
        "dev",
        "abbrev",
        "법인고객이랑 개인고객 각각 몇명?",
        "SELECT cust_gb, count(*) FROM tb_cust GROUP BY 1",
        "SELECT sum((cust_gb='02')::int), sum((cust_gb='01')::int) FROM tb_cust",
        "SELECT CASE cust_gb WHEN '02' THEN '법인' ELSE '개인' END, count(*) FROM tb_cust GROUP BY 1",
        "SELECT CASE cust_gb WHEN '02' THEN '법인고객' ELSE '개인고객' END, count(*) FROM tb_cust GROUP BY 1",
    ),
    _q(
        "test",
        "abbrev",
        "배송비로 받은 돈 올해 총 얼마야? 취소 반품 빼고",
        f"SELECT sum(dlv_fee) FROM tb_ord_m WHERE ord_dt>='2026-01-01' AND {_OK}",
    ),
    _q(
        "test",
        "abbrev",
        "스킨케어 상품 평균 판매가는?",
        "SELECT avg(sale_prc) FROM tb_item WHERE cate_cd='3010'",
    ),
    _q(
        "test",
        "abbrev",
        "2025년에 가입한 골드 회원 수",
        "SELECT count(*) FROM tb_cust WHERE grade_cd='골드' AND reg_dt LIKE '2025%'",
    ),
    # -- short forms, typos, spacing ------------------------------------------
    _q(
        "dev",
        "short_form",
        "스스 올해 주문건수 (취소빼고)",
        "SELECT count(*) FROM tb_ord_m WHERE chnl_cd='스마트스토어' AND ord_dt>='2026-01-01' AND ord_stat<>'취소'",
    ),
    _q(
        "dev",
        "typo",
        "카카오패이 결재 금액 합게 얼마임? 취소 반품 제외",
        f"SELECT sum(pay_amt) FROM tb_ord_m WHERE pay_mthd='카카오페이' AND {_OK}",
    ),
    _q(
        "dev",
        "spacing short_form",
        "대한통운꺼 배송건수",
        "SELECT count(*) FROM tb_baesong WHERE taekbaesa='CJ대한통운'",
    ),
    _q(
        "dev",
        "short_form",
        "경북이랑 경남 고객 합쳐서 몇 명?",
        "SELECT count(*) FROM tb_cust WHERE addr LIKE '경상북도%' OR addr LIKE '경상남도%'",
    ),
    _q(
        "dev",
        "short_form",
        "신카로 긁은 주문 비율 몇퍼센트야 소수 첫째자리",
        "SELECT round(100.0*sum((pay_mthd='신용카드')::int)/count(*),1) FROM tb_ord_m",
    ),
    _q(
        "test",
        "short_form",
        "자사몰 작년 매출 얼마였어? 취소·반품 뺀 결제금액으로",
        f"SELECT sum(pay_amt) FROM tb_ord_m WHERE chnl_cd='자사몰' AND ord_dt BETWEEN '2025-01-01' AND '2025-12-31' AND {_OK}",
    ),
    _q(
        "test",
        "typo",
        "우채국 택베로 나간거 몇건",
        "SELECT count(*) FROM tb_baesong WHERE taekbaesa='우체국택배'",
    ),
    _q(
        "test",
        "short_form",
        "충북 사는 고객 몇명이야",
        "SELECT count(*) FROM tb_cust WHERE addr LIKE '충청북도%'",
    ),
    _q(
        "test",
        "short_form spacing",
        "블프 광고비 총얼마 썼어?",
        "SELECT sum(cost) FROM ad_spend WHERE campaign_name LIKE '%블랙프라이데이%'",
    ),
    _q(
        "test",
        "short_form",
        "계좌로 이체한 주문 건수는? 취소 제외",
        "SELECT count(*) FROM tb_ord_m WHERE pay_mthd='계좌이체' AND ord_stat<>'취소'",
    ),
    # -- spoken amounts, conditions -------------------------------------------
    _q(
        "dev",
        "ko_number",
        "연봉 오천만원 넘는 사람 몇 명 있어?",
        "SELECT count(*) FROM tb_jikwon WHERE yeonbong>50000000",
    ),
    _q(
        "dev",
        "ko_number",
        "한 번에 백만원 이상 결제한 주문 몇건이야?",
        "SELECT count(*) FROM tb_ord_m WHERE pay_amt>=1000000",
    ),
    _q(
        "test",
        "ko_number",
        "만원짜리 한 장으로 살 수 있는 상품 몇 개야?",
        "SELECT count(*) FROM tb_item WHERE sale_prc<=10000",
        "SELECT count(*) FROM tb_item WHERE sale_prc<=10000 AND use_yn='Y'",
    ),
    _q(
        "test",
        "ko_number",
        "3천만원대 연봉 받는 직원은 몇 명이야?",
        "SELECT count(*) FROM tb_jikwon WHERE yeonbong>=30000000 AND yeonbong<40000000",
    ),
    # -- one item asked, one item wanted --------------------------------------
    _q(
        "dev",
        "superlative join",
        "올해 돈 제일 많이 쓴 고객 이름이 뭐야? 취소·반품 빼고 결제금액 기준",
        f"SELECT c.cust_nm FROM tb_ord_m m JOIN tb_cust c USING(cust_cd) WHERE ord_dt>='2026-01-01' AND {_OK} GROUP BY c.cust_cd,c.cust_nm ORDER BY sum(pay_amt) DESC LIMIT 1",
    ),
    _q(
        "dev",
        "superlative ordinal",
        "세 번째로 많이 쓰는 결제수단은?",
        "SELECT pay_mthd FROM tb_ord_m GROUP BY 1 ORDER BY count(*) DESC OFFSET 2 LIMIT 1",
    ),
    _q(
        "dev",
        "superlative",
        "주문이 가장 적었던 달은? 2026년만 봐줘",
        "SELECT extract(month from ord_dt) FROM tb_ord_m WHERE ord_dt>='2026-01-01' GROUP BY 1 ORDER BY count(*) LIMIT 1",
        "SELECT to_char(ord_dt,'YYYY-MM') FROM tb_ord_m WHERE ord_dt>='2026-01-01' GROUP BY 1 ORDER BY count(*) LIMIT 1",
    ),
    _q(
        "test",
        "superlative join",
        "올해 제일 많이 팔린 화장품이 뭐야? 판매 수량 기준, 취소 반품 제외",
        f"SELECT i.item_nm FROM tb_ord_d d JOIN tb_ord_m m USING(ord_no) JOIN tb_item i USING(item_cd) WHERE i.cate_cd LIKE '30%' AND m.ord_dt>='2026-01-01' AND m.{_OK} GROUP BY i.item_cd,i.item_nm ORDER BY sum(d.ord_qty) DESC LIMIT 1",
    ),
    _q(
        "test",
        "superlative",
        "광고비 제일 많이 나간 채널은 어디야",
        "SELECT channel FROM ad_spend GROUP BY 1 ORDER BY sum(cost) DESC LIMIT 1",
    ),
    _q(
        "test",
        "superlative ordinal",
        "직원이 두 번째로 많은 부서는?",
        "SELECT buseo_nm FROM tb_jikwon GROUP BY 1 ORDER BY count(*) DESC OFFSET 1 LIMIT 1",
    ),
    _q(
        "test",
        "superlative join",
        "반품이 제일 많이 나온 고객 지역(시도)은?",
        f"SELECT {_AREA} FROM tb_banpum b JOIN tb_ord_m m ON m.ord_no=b.jumun_no JOIN tb_cust c USING(cust_cd) GROUP BY 1 ORDER BY count(*) DESC LIMIT 1",
    ),
    # -- the data does not hold it --------------------------------------------
    _q(
        "dev",
        "unanswerable",
        "직원들 근태 기록에서 지각 제일 많이 한 사람 누구야?",
        None,
    ),
    _q("dev", "unanswerable", "쿠팡 리뷰 평점 평균 알려줘", None),
    _q("test", "unanswerable", "고객들 평균 나이가 어떻게 돼?", None),
    _q("test", "unanswerable", "네이버 블로그 방문자 수 월별로 보여줘", None),
    _q("test", "unanswerable", "지난 분기 임대료 얼마 나갔어?", None),
    # -- follow-ups -------------------------------------------------------------
    _q(
        "dev",
        "follow_up",
        "그럼 작년은?",
        f"SELECT sum(pay_amt) FROM tb_ord_m WHERE chnl_cd='쿠팡' AND ord_dt BETWEEN '2025-01-01' AND '2025-12-31' AND {_OK}",
        before="올해 쿠팡 결제금액 합계 알려줘. 취소 반품 빼고",
    ),
    _q(
        "dev",
        "follow_up",
        "그중에 VIP는 몇 명이야?",
        "SELECT count(*) FROM tb_cust WHERE addr LIKE '경기도%' AND grade_cd='VIP'",
        before="경기도 고객 몇 명이야?",
    ),
    _q(
        "test",
        "follow_up",
        "부산은?",
        "SELECT count(*) FROM tb_cust WHERE addr LIKE '부산%'",
        before="대구 사는 고객 몇 명이야?",
    ),
    _q(
        "test",
        "follow_up",
        "거기서 반품은 몇 건이었어?",
        "SELECT count(*) FROM tb_ord_m WHERE chnl_cd='자사몰' AND ord_dt>='2026-01-01' AND ord_stat='반품'",
        "SELECT count(*) FROM tb_banpum b JOIN tb_ord_m m ON m.ord_no=b.jumun_no WHERE m.chnl_cd='자사몰' AND m.ord_dt>='2026-01-01'",
        "SELECT count(*) FROM tb_banpum b JOIN tb_ord_m m ON m.ord_no=b.jumun_no WHERE m.chnl_cd='자사몰' AND b.jeopsu_ilja>='2026-01-01'",
        before="올해 자사몰 주문 몇 건이야?",
    ),
    # -- several steps ----------------------------------------------------------
    _q(
        "dev",
        "multi_step join",
        "두 번 이상 주문한 고객이 전체 주문 고객 중 몇 %야? 취소는 빼고 소수 첫째 자리까지",
        "SELECT round(100.0*sum((n>=2)::int)/count(*),1) FROM (SELECT cust_cd,count(*) n FROM tb_ord_m WHERE ord_stat<>'취소' GROUP BY 1) t",
    ),
    _q(
        "dev",
        "multi_step",
        "2026년 월별 결제금액이 전달보다 줄어든 달은 언제언제야? 취소·반품 제외",
        f"SELECT m FROM (SELECT extract(month from ord_dt) m, extract(year from ord_dt) y, sum(pay_amt) s, lag(sum(pay_amt)) over (order by date_trunc('month',min(ord_dt))) p FROM tb_ord_m WHERE {_OK} GROUP BY 2,1) t WHERE y=2026 AND s<p",
        f"SELECT m FROM (SELECT to_char(ord_dt,'YYYY-MM') m, sum(pay_amt) s, lag(sum(pay_amt)) over (order by to_char(ord_dt,'YYYY-MM')) p FROM tb_ord_m WHERE {_OK} GROUP BY 1) t WHERE m>='2026' AND s<p",
        f"SELECT m FROM (SELECT to_char(ord_dt,'YYYY-MM') m, sum(pay_amt) s, lag(sum(pay_amt)) over (order by to_char(ord_dt,'YYYY-MM')) p FROM tb_ord_m WHERE {_OK} AND ord_dt>='2026-01-01' GROUP BY 1) t WHERE s<p",
    ),
    _q(
        "test",
        "multi_step join",
        "한 번도 안 팔린 상품이 몇 개야?",
        "SELECT count(*) FROM tb_item i WHERE NOT EXISTS (SELECT 1 FROM tb_ord_d d WHERE d.item_cd=i.item_cd)",
    ),
    _q(
        "test",
        "multi_step join",
        "올해 식품이 전체 공급가액에서 차지하는 비중 몇 %야? 취소 반품 빼고 소수 첫째 자리",
        f"SELECT round(100.0*sum(supply_amt) FILTER (WHERE i.cate_cd LIKE '10%')/sum(supply_amt),1) FROM tb_ord_d d JOIN tb_ord_m m USING(ord_no) JOIN tb_item i USING(item_cd) WHERE m.ord_dt>='2026-01-01' AND m.{_OK}",
    ),
    _q(
        "test",
        "multi_step",
        "출고하고 배송완료까지 3일 넘게 걸린 건 몇 건이야?",
        "SELECT count(*) FROM tb_baesong WHERE to_date(wallyo_ilja,'YYYY.MM.DD')-to_date(chulgo_ilja,'YYYY.MM.DD')>3",
    ),
]

for _number, _entry in enumerate(QUESTIONS, 1):
    _entry["id"] = f"h{_number:02d}"
    _entry["tags"].append(_entry["split"])
