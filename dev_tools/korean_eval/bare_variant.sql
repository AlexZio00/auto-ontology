-- SPDX-License-Identifier: Apache-2.0
-- The harder fixture: korean_smb with every comment removed and four tables
-- renamed to romanized Korean, so column meaning is left to names and values.
--   CREATE DATABASE korean_bare TEMPLATE korean_smb;
--   psql -d korean_bare -f dev_tools/korean_eval/bare_variant.sql
ALTER TABLE tb_rtn RENAME TO tb_banpum;
ALTER TABLE tb_banpum RENAME COLUMN rtn_no TO banpum_no;
ALTER TABLE tb_banpum RENAME COLUMN ord_no TO jumun_no;
ALTER TABLE tb_banpum RENAME COLUMN rtn_dt TO jeopsu_ilja;
ALTER TABLE tb_banpum RENAME COLUMN rtn_rsn_cd TO sayu_cd;
ALTER TABLE tb_banpum RENAME COLUMN rtn_amt TO hwanbul_geumaek;

ALTER TABLE "직원" RENAME TO tb_jikwon;
ALTER TABLE tb_jikwon RENAME COLUMN "사번" TO sabun;
ALTER TABLE tb_jikwon RENAME COLUMN "성명" TO seongmyeong;
ALTER TABLE tb_jikwon RENAME COLUMN "부서명" TO buseo_nm;
ALTER TABLE tb_jikwon RENAME COLUMN "직급" TO jikgeup;
ALTER TABLE tb_jikwon RENAME COLUMN "주민등록번호" TO jumin_no;
ALTER TABLE tb_jikwon RENAME COLUMN "휴대전화" TO hp_no;
ALTER TABLE tb_jikwon RENAME COLUMN "입사일자" TO ipsa_ilja;
ALTER TABLE tb_jikwon RENAME COLUMN "연봉" TO yeonbong;

ALTER TABLE tb_stock RENAME TO tb_jaego;
ALTER TABLE tb_jaego RENAME COLUMN wh_cd TO changgo_cd;
ALTER TABLE tb_jaego RENAME COLUMN item_cd TO sangpum_cd;
ALTER TABLE tb_jaego RENAME COLUMN stock_qty TO jaego_suryang;
ALTER TABLE tb_jaego RENAME COLUMN safe_qty TO anjeon_suryang;
ALTER TABLE tb_jaego RENAME COLUMN base_dt TO gijun_ilja;

ALTER TABLE tb_dlv RENAME TO tb_baesong;
ALTER TABLE tb_baesong RENAME COLUMN ord_no TO jumun_no;
ALTER TABLE tb_baesong RENAME COLUMN dlv_co TO taekbaesa;
ALTER TABLE tb_baesong RENAME COLUMN invc_no TO songjang_no;
ALTER TABLE tb_baesong RENAME COLUMN rcv_nm TO suryeongin;
ALTER TABLE tb_baesong RENAME COLUMN rcv_hp TO suryeongin_hp;
ALTER TABLE tb_baesong RENAME COLUMN rcv_addr TO baesongji;
ALTER TABLE tb_baesong RENAME COLUMN ship_dt TO chulgo_ilja;
ALTER TABLE tb_baesong RENAME COLUMN cmpl_dt TO wallyo_ilja;

DO $$
DECLARE r record;
BEGIN
  FOR r IN SELECT c.relname, a.attname
           FROM pg_class c JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum > 0
           WHERE c.relkind = 'r' AND c.relnamespace = 'public'::regnamespace
             AND NOT a.attisdropped
  LOOP
    EXECUTE format('COMMENT ON TABLE %I IS NULL', r.relname);
    EXECUTE format('COMMENT ON COLUMN %I.%I IS NULL', r.relname, r.attname);
  END LOOP;
END $$;
