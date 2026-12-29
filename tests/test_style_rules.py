# -*- coding: utf-8 -*-
"""문체 규칙 (references/style_rules.yaml): 걸려야 하는 문장과, 비슷하지만 통과해야 하는 문장."""
import os
import unittest

from support import HERE

import check
import cover_check


def found(text, kind="sentence"):
    """걸린 (수준, 종류) 목록."""
    return [(i["level"], i["kind"]) for i in check.lint({}, texts=[("x", text, kind)])]


ERROR, WARN = [("error", "상투어")], [("warn", "번역투·개념어")]


class StyleRules(unittest.TestCase):
    def check_table(self, rows, kind="sentence"):
        for text, want in rows:
            with self.subTest(text=text):
                self.assertEqual(found(text, kind), want)

    def test_cliches(self):
        self.check_table([
            ("앱 실행 안정성 확보", ERROR),
            ("앱을 켤 때 멈추던 기기 3종에서 정상 실행", []),
            ("이미지 캐시를 지워 저장 공간 200MB 확보", []),
            ("테스트 기기 12대를 확보해 화면 크기별로 확인", []),
            ("안정성을 미리 확보", ERROR),
            ("신뢰성까지 확보", ERROR),
            ("안정성도 확보", ERROR),
            ("안전성 확보", ERROR),
            ("녹음 파일까지 확보", []),
            ("시험 기기도 확보", []),
            ("안정성과 확장성을 모두 확보", ERROR),
            ("성능이 확보된 뒤 배포", ERROR),
            ("한국어 음성 확보가 어려워 합성 음성으로 학습", []),
            ("라벨 속성 확보 뒤 다시 학습", []),
            ("성능을 재려고 기기를 확보", []),
            ("핵심 기능 개발", ERROR),
            ("핵심 웹 지표 LCP 4.1초 → 1.6초", []),
            ("핵심 지표를 팀과 새로 정함", []),
            ("핵심 웹 기능 개발", ERROR),
            ("예약을 핵심 도메인으로 두고 알림을 분리", []),
            ("핵심 성과 지표를 매일 집계", []),
            ("업무 혁신에 앞장섬", ERROR),
            ("혁신금융서비스로 지정된 송금 화면 개발", []),
            ("교내 창업 대회 혁신상", []),
            ("디지털혁신처 근무", []),
            ("혁신상품 기획", ERROR),
            ("디지털 혁신을 이끎", ERROR),
            ("코드 분할을 통해 첫 화면 시간 단축", ERROR),
            ("캐시를 통해 요청을 줄임", ERROR),
            ("CDN을 통해 트래픽을 분산", ERROR),
            ("리팩터링을 통해 연결을 재사용", ERROR),
            ("프록시를 통해 들어온 요청만 허용", []),
            ("VPN을 통해서 접속하는 사내 화면", []),
            ("게이트웨이를 통하여 나가는 요청만 기록", []),
            ("협업을 통하여 일정 단축", ERROR),
            ("사용자 의견을 기반으로 화면 개선", ERROR),
            ("졸업 작품을 성공적으로 출시", ERROR),
            ("결제가 성공한 뒤에만 완료 화면을 보여 줌", []),
            ("로딩 속도를 획기적으로 개선", ERROR),
            ("알림이 원활하게 전달되도록 개선", ERROR),
            ("기기를 다양하게 지원", ERROR),
            ("기기 다양성이 커 화면 크기별로 확인", []),
            ("견고하게 설계", ERROR),
            ("단순히 버그를 고치는 데 그치지 않고 테스트까지 작성", ERROR),
            ("단순 반복 확인은 스크립트로 옮김", []),
        ])

    def test_translationese(self):
        self.check_table([
            ("디자인 토큰 일원화", WARN),
            ("Flutter 기반으로 개발", WARN),
            ("이벤트 기반 구조로 바꿈", []),
            ("코드 분할을 통한 첫 화면 시간 단축", WARN),
            ("프록시를 통한 요청 차단", WARN),
            ("프록시로 들어온 요청을 차단", []),
            ("인덱스를 추가함으로써 조회 시간 단축", WARN),
            ("화면에 보여지는 목록을 1초마다 갱신", WARN),
            ("화면에 보여 주는 목록을 1초마다 갱신", []),
            ("데이터 신뢰성 제고", WARN),
            ("이미지 크기가 문제고 네트워크는 아니었음", []),
            ("유지보수가 용이한 구조", WARN),
            ("서버 비용이 하루 3만 원 줄어듦", []),
            ("다수의 기기에서 확인", WARN),
            ("다수결로 리더를 정함", []),
            ("사내 클러스터를 안정적으로 운영", WARN),
            ("안정 버전으로 올림", []),
            ("테스트 자동화를 주도적으로 진행", WARN),
            ("테스트 자동화 범위 설계를 주도", []),
            ("동아리 앱 개발에 참여", WARN),
            ("팀 프로젝트에 참여했습니다. 화면 세 개를 맡았습니다.", WARN),
            ("앱 실행 속도 30% 개선", WARN),
            ("앱 실행 속도 3.2초 → 2.2초 (30% 개선)", []),
            ("지난 분기 대비 문의 30% 감소", []),
            ("결제 완료율 62%에서 71%로 증가", []),
            ("팀 프로젝트에 참여했습니다만 화면은 혼자 만들었습니다.", []),
            ("참여한 팀에서 화면 세 개를 맡았습니다.", []),
            ("스터디 참여자 12명 모집", []),
        ])

    def test_public_names_of_any_field_pass(self):
        """널리 아는 공개 이름은 분야와 상관없이 사내 이름으로 보지 않는다."""
        self.check_table([
            ("WebView로 띄우던 결제 화면을 앱 화면으로 바꿈", []),
            ("ViewModel에 남던 입력값을 DataStore로 옮김", []),
            ("DataFrame을 나눠 읽어 메모리 부족을 없앰", []),
            ("GitOps로 배포 기록을 남김", []),
            ("AppStore 심사 반려 사유를 정리", []),
            ("MonoBehaviour에 몰린 전투 계산을 분리", []),
            ("OrderSyncHelper를 고쳐 중복 전송을 막음", [("warn", "사내 고유 이름")]),
        ])

    def test_terms_of_the_field_pass(self):
        """분야마다 정확한 용어로 쓰는 말은 걸리지 않는다."""
        self.check_table([
            ("트랜잭션 격리 수준을 READ COMMITTED로 낮춤", []),
            ("계약이 성립한 주문만 정산", []),
            ("hydration 불일치로 깜빡이던 첫 화면을 고침", []),
            ("회귀 테스트를 환불 흐름 6개로 좁힘", []),
            ("늦게 도착한 이벤트까지 넣어 매출을 다시 집계", []),
            ("인증서 갱신을 사람 손에서 스크립트로 옮김", []),
        ])

    def test_cover_letter_sentences(self):
        """자기소개서는 같은 목록을 '~습니다' 문장에 쓰고, 기호 규칙은 쓰지 않는다."""
        self.check_table([
            ("이 경험을 바탕으로 귀사에 도움이 되겠습니다.", WARN),
            ("이 일을 겪은 뒤 화면을 만들기 전에 접근성부터 확인합니다.", []),
            ("맡은 자리에서 역량을 발휘하겠습니다.", WARN),
            ("사용성을 높이려고 노력했습니다.", WARN),
            ("사용자 다섯 명에게 화면을 보여 주고 막히는 곳을 찾았습니다.", []),
            ("기획·디자인·개발·배포를 모두 맡았습니다.", []),
        ], kind="prose")

    def test_cover_example_still_fails(self):
        path = os.path.join(os.path.dirname(HERE), "data", "applications", "cover.example.yaml")
        _, _, issues = cover_check.run(path)
        self.assertEqual([(i["where"], i["msg"].split("'")[1]) for i in issues if i["level"] == "error"],
                         [("문항 2", "다양한"), ("문항 2", "을 통해")])

    def test_symbols(self):
        count, use = [("error", "기호 개수")], [("error", "화살표 용도")]
        self.check_table([
            ("로그인·결제 화면의 설계·구현을 맡음", []),
            ("기획·디자인·개발·배포를 맡음", count),
            ("원인은 이미지 — 원본 크기 — 였음", count),
            ("첫 화면 4.1초 → 1.6초, 이탈률 38% → 21%", []),
            ("Java 8 → 17 전환", []),
            ("배포 주기 2주 → 매일", []),
            ("수동 확인 주 3회 → 없음", []),
            ("수집 → 정제 → 적재 순서로 처리", use),
            ("수동 배포 → 자동 배포", use),
        ])

    def test_names_and_parentheses(self):
        name, gloss = [("warn", "사내 고유 이름")], [("warn", "괄호 풀이")]
        self.check_table([
            ("`CouponSheet` 다시 그리는 횟수를 줄임", name),
            ("OpenTelemetry로 호출 구간을 남김", []),
            ("점검 시간(maintenance window) 안에 배포", gloss),
            ("번들러(webpack) 설정을 옮김", []),
        ])

    def test_placeholders(self):
        left = [("error", "플레이스홀더")]
        self.check_table([
            ("TODO를 채울 것", left),
            ("Todo앱을 React로 구현", []),
            ("수치는 TBD입니다", left),
            ("[확인 필요] 하루 방문 300명", left),
            ("오류 N건 감소", left),
            ("화면 1개마다 요청 1회", []),
        ])


if __name__ == "__main__":
    unittest.main()
