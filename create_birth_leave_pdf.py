from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, KeepTogether
from reportlab.pdfgen import canvas
from pathlib import Path

OUT = Path('/mnt/d/workspace/출산휴가_회사비용절감_쉬운설명.pdf')
FONT = '/mnt/c/Windows/Fonts/NotoSansKR-VF.ttf'
BOLD = '/mnt/c/Windows/Fonts/malgunbd.ttf'
REG = '/mnt/c/Windows/Fonts/malgun.ttf'

# Variable font can be finicky in PDFs; Malgun Gothic is reliable on Windows.
pdfmetrics.registerFont(TTFont('KR', REG))
pdfmetrics.registerFont(TTFont('KRBold', BOLD))

PAGE_W, PAGE_H = A4

class NumberedCanvas(canvas.Canvas):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []
    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()
    def save(self):
        page_count = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self.setFont('KR', 8)
            self.setFillColor(colors.HexColor('#6B7280'))
            self.drawRightString(PAGE_W - 15*mm, 9*mm, f'{self._pageNumber} / {page_count}')
            self.saveState()
            self.restoreState()
            super().showPage()
        super().save()

def P(text, style):
    text = text.replace('\n', '<br/>')
    return Paragraph(text, style)

def bullet(items, style):
    story=[]
    for item in items:
        story.append(P('• ' + item, style))
    return story

styles = getSampleStyleSheet()
base = ParagraphStyle('base', parent=styles['Normal'], fontName='KR', fontSize=10.4, leading=16, textColor=colors.HexColor('#1F2937'), wordWrap='CJK', spaceAfter=4)
small = ParagraphStyle('small', parent=base, fontSize=8.7, leading=13, textColor=colors.HexColor('#4B5563'))
title = ParagraphStyle('title', parent=base, fontName='KRBold', fontSize=24, leading=32, alignment=TA_CENTER, textColor=colors.white)
subtitle = ParagraphStyle('subtitle', parent=base, fontSize=12.8, leading=19, alignment=TA_CENTER, textColor=colors.white)
h1 = ParagraphStyle('h1', parent=base, fontName='KRBold', fontSize=17, leading=23, textColor=colors.HexColor('#0F172A'), spaceBefore=10, spaceAfter=7)
h2 = ParagraphStyle('h2', parent=base, fontName='KRBold', fontSize=13.5, leading=19, textColor=colors.HexColor('#111827'), spaceBefore=8, spaceAfter=5)
bold = ParagraphStyle('bold', parent=base, fontName='KRBold')
center_bold = ParagraphStyle('center_bold', parent=bold, alignment=TA_CENTER, fontSize=13, leading=18)
script_style = ParagraphStyle('script', parent=base, fontSize=10.3, leading=17, textColor=colors.white)

story=[]

# Cover block
cover_data = [[P('회사에 쉽게 설명하는 자료', ParagraphStyle('eyebrow', parent=subtitle, fontName='KRBold', fontSize=10, leading=14)),
               P('출산휴가·배우자 출산휴가 때<br/>회사가 돈을 아끼는 방법', title),
               P('핵심은 “휴가를 안 쓰는 것”이 아니라,<br/>회사가 받을 수 있는 정부지원금을 놓치지 않는 것입니다.', subtitle)]]
cover = Table(cover_data, colWidths=[170*mm], rowHeights=[82*mm])
cover.setStyle(TableStyle([
    ('BACKGROUND',(0,0),(-1,-1), colors.HexColor('#0F766E')),
    ('BOX',(0,0),(-1,-1), 0, colors.HexColor('#0F766E')),
    ('VALIGN',(0,0),(-1,-1),'MIDDLE'),
    ('ALIGN',(0,0),(-1,-1),'CENTER'),
    ('LEFTPADDING',(0,0),(-1,-1),12),('RIGHTPADDING',(0,0),(-1,-1),12),
]))
story.append(cover)
story.append(Spacer(1,8*mm))

# One-line conclusion
conclusion = Table([[P('<b>한 줄 결론</b><br/>회사 비용을 줄이려면 <b>고용24에서 받을 수 있는 지원금</b>을 먼저 확인하고, 그 조건에 맞춰 휴가 일정을 잡는 것이 가장 좋습니다.', base)]], colWidths=[170*mm])
conclusion.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,-1), colors.HexColor('#FFFBEB')),('BOX',(0,0),(-1,-1),1,colors.HexColor('#F59E0B')),('LEFTPADDING',(0,0),(-1,-1),10),('RIGHTPADDING',(0,0),(-1,-1),10),('TOPPADDING',(0,0),(-1,-1),8),('BOTTOMPADDING',(0,0),(-1,-1),8)]))
story.append(conclusion)

story.append(P('1. 아주 쉽게 말하면', h1))

cards = Table([
    [P('<b>아내 회사</b><br/>아내의 <b>출산전후휴가 급여</b>를 고용보험에서 지원받을 수 있는지 확인합니다.', base),
     P('<b>남편 회사</b><br/>남편의 <b>배우자 출산휴가 20일</b>에 대해 고용보험 급여와 업무분담지원금을 받을 수 있는지 확인합니다.', base)]
], colWidths=[83*mm,83*mm])
cards.setStyle(TableStyle([('BACKGROUND',(0,0),(0,0),colors.HexColor('#ECFDF5')),('BACKGROUND',(1,0),(1,0),colors.HexColor('#EFF6FF')),('BOX',(0,0),(-1,-1),0.8,colors.HexColor('#D1D5DB')),('INNERGRID',(0,0),(-1,-1),0.8,colors.HexColor('#D1D5DB')),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),9),('RIGHTPADDING',(0,0),(-1,-1),9),('TOPPADDING',(0,0),(-1,-1),8),('BOTTOMPADDING',(0,0),(-1,-1),8)]))
story.append(cards)

story.append(Spacer(1,3*mm))
story.append(P('<b>가장 먼저 확인할 말</b><br/>“우리 회사가 우선지원대상기업인가요?”<br/>쉽게 말해 중소기업에 가까운 회사인지 확인하는 것입니다. 여기에 해당하면 받을 수 있는 지원금이 훨씬 많습니다.', base))

story.append(P('2. 아내 회사가 아낄 수 있는 돈', h1))
story.append(P('아내는 보통 <b>출산전후휴가 90일</b>을 사용합니다. 이때 회사가 전부 부담하는 것이 아니라, 조건이 맞으면 고용보험에서 급여를 지원합니다.', base))

data = [[P('<b>회사 종류</b>', bold), P('<b>쉽게 설명</b>', bold), P('<b>회사 부담</b>', bold)],
        [P('우선지원대상기업', base), P('고용보험에서 출산휴가 급여를 많이 지원', base), P('회사는 차액 위주로 부담', base)],
        [P('대기업', base), P('초반 60일은 회사 부담이 큼', base), P('마지막 30일은 고용보험 지원 가능', base)]]
t = Table(data, colWidths=[38*mm,72*mm,56*mm])
t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#0F766E')),('TEXTCOLOR',(0,0),(-1,0),colors.white),('GRID',(0,0),(-1,-1),0.5,colors.HexColor('#D1D5DB')),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),6),('RIGHTPADDING',(0,0),(-1,-1),6),('TOPPADDING',(0,0),(-1,-1),6),('BOTTOMPADDING',(0,0),(-1,-1),6)]))
story.append(t)
story.append(P('<b>아내 회사에 알려줄 핵심:</b> “출산전후휴가 급여를 고용24에서 신청하면 회사 부담을 줄일 수 있습니다.”', base))

story.append(P('3. 남편 회사가 아낄 수 있는 돈', h1))
story.append(P('남편은 <b>배우자 출산휴가 20일</b>을 사용할 수 있습니다. 회사가 우선지원대상기업이면 배우자 출산휴가급여 지원을 받을 수 있습니다.', base))
story.extend(bullet(['배우자 출산휴가급여 신청', '동료가 업무를 나눠 맡으면 업무분담지원금 검토', '필요하면 대체인력지원금 검토'], base))

story.append(PageBreak())
story.append(P('4. 중요한 선택: 나눠 쓸까, 연속으로 쓸까?', h1))
story.append(P('휴가를 어떻게 쓰느냐에 따라 회사 입장에서 유리한 점이 달라집니다.', base))

data = [[P('<b>방법</b>', bold), P('<b>회사에 좋은 점</b>', bold), P('<b>주의할 점</b>', bold)],
        [P('<b>5일씩 나눠 쓰기</b>', base), P('업무 공백이 작습니다. 회사가 일정을 맞추기 쉽습니다.', base), P('일부 지원금 조건에서는 불리할 수 있습니다.', base)],
        [P('<b>20일 연속 쓰기</b>', base), P('업무분담지원금 조건에 더 맞을 수 있습니다. 회사가 지원금을 받을 가능성이 커질 수 있습니다.', base), P('한 번에 오래 빠져서 업무 공백은 큽니다.', base)]]
t = Table(data, colWidths=[40*mm,78*mm,48*mm])
t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#0F766E')),('GRID',(0,0),(-1,-1),0.5,colors.HexColor('#D1D5DB')),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),6),('RIGHTPADDING',(0,0),(-1,-1),6),('TOPPADDING',(0,0),(-1,-1),6),('BOTTOMPADDING',(0,0),(-1,-1),6)]))
story.append(t)

choice_box = Table([[P('<b>가장 좋은 말</b><br/>“저는 나눠서 쓸 수도 있고, 회사 지원금 조건상 20일 연속이 더 유리하면 그 방식도 맞추겠습니다.”', center_bold)]], colWidths=[166*mm])
choice_box.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,-1),colors.HexColor('#FFFBEB')),('BOX',(0,0),(-1,-1),1,colors.HexColor('#F59E0B')),('LEFTPADDING',(0,0),(-1,-1),10),('RIGHTPADDING',(0,0),(-1,-1),10),('TOPPADDING',(0,0),(-1,-1),8),('BOTTOMPADDING',(0,0),(-1,-1),8)]))
story.append(Spacer(1,3*mm)); story.append(choice_box)

story.append(P('5. 회사가 받을 수 있는 지원금 종류', h1))
data = [[P('<b>지원금 이름</b>', bold), P('<b>언제 받나?</b>', bold), P('<b>쉽게 말하면</b>', bold)],
        [P('출산전후휴가 급여', base), P('아내가 출산휴가를 쓸 때', base), P('아내 회사의 급여 부담을 줄여주는 돈', base)],
        [P('배우자 출산휴가 급여', base), P('남편이 배우자 출산휴가를 쓸 때', base), P('남편 회사의 유급휴가 부담을 줄여주는 돈', base)],
        [P('업무분담지원금', base), P('동료가 빠진 업무를 나눠 맡을 때', base), P('동료에게 수당을 주면 회사가 일부 보전받는 돈', base)],
        [P('대체인력지원금', base), P('회사가 대체인력을 뽑을 때', base), P('대체인력 인건비를 줄여주는 돈', base)],
        [P('육아휴직 지원금', base), P('육아휴직을 30일 이상 쓸 때', base), P('육아휴직을 허용한 회사에 주는 지원금', base)]]
t = Table(data, colWidths=[48*mm,53*mm,65*mm])
t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#0F766E')),('GRID',(0,0),(-1,-1),0.5,colors.HexColor('#D1D5DB')),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),5),('RIGHTPADDING',(0,0),(-1,-1),5),('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5)]))
story.append(t)

story.append(PageBreak())
story.append(P('6. 인사팀에 확인할 체크리스트', h1))
check_items = ['우리 회사가 우선지원대상기업인지', '배우자 출산휴가급여 신청이 가능한지', '20일 연속 사용하면 업무분담지원금을 받을 수 있는지', '나눠 쓰면 지원금이 줄거나 못 받는지', '대체인력지원금과 업무분담지원금 중 뭐가 더 유리한지', '고용24에서 어떤 서류가 필요한지']
for item in check_items:
    story.append(P('□ ' + item, base))

story.append(P('7. 회사에 그대로 말하면 되는 문장', h1))
script = '''출산 관련 휴가는 법정휴가라 사용해야 하는 상황입니다.<br/><br/>
다만 회사 부담을 줄일 수 있는 방법을 알아봤습니다.<br/><br/>
회사가 우선지원대상기업이면 고용24를 통해 배우자 출산휴가급여, 업무분담지원금, 대체인력지원금 등을 받을 수 있는 것으로 보입니다.<br/><br/>
저는 회사가 지원금을 가장 잘 받을 수 있는 방식에 맞춰 휴가 일정을 조정하겠습니다.<br/><br/>
업무 공백을 줄이려면 나눠서 사용할 수 있고, 지원금 조건상 20일 연속 사용이 더 유리하면 그 방식도 검토하겠습니다.'''
script_box = Table([[P(script, script_style)]], colWidths=[166*mm])
script_box.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,-1),colors.HexColor('#111827')),('BOX',(0,0),(-1,-1),0,colors.HexColor('#111827')),('LEFTPADDING',(0,0),(-1,-1),11),('RIGHTPADDING',(0,0),(-1,-1),11),('TOPPADDING',(0,0),(-1,-1),10),('BOTTOMPADDING',(0,0),(-1,-1),10)]))
story.append(script_box)

story.append(P('8. 최종 추천', h1))
story.extend(bullet(['먼저 회사가 <b>우선지원대상기업</b>인지 확인합니다.', '고용24에서 받을 수 있는 지원금을 인사팀이 확인합니다.', '지원금 조건에 맞춰 <b>분할 사용</b> 또는 <b>20일 연속 사용</b>을 결정합니다.', '동료 업무분담이나 대체인력 채용이 있으면 지원금도 같이 신청합니다.'], base))

warning = Table([[P('<b>주의</b><br/>제도는 회사 규모, 고용보험 가입 상태, 신청 시점, 고용24 안내에 따라 달라질 수 있습니다. 최종 신청 전에는 회사 인사팀 또는 고용노동부 1350, 고용24에서 반드시 확인하는 것이 좋습니다.', base)]], colWidths=[166*mm])
warning.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,-1),colors.HexColor('#FEF2F2')),('BOX',(0,0),(-1,-1),1,colors.HexColor('#FCA5A5')),('LEFTPADDING',(0,0),(-1,-1),9),('RIGHTPADDING',(0,0),(-1,-1),9),('TOPPADDING',(0,0),(-1,-1),7),('BOTTOMPADDING',(0,0),(-1,-1),7)]))
story.append(warning)
story.append(Spacer(1,3*mm))
story.append(P('참고 기준: 고용24 배우자 출산휴가/급여 안내, 고용노동부 출산육아기 고용안정장려금 안내, 생활법령정보 출산전후휴가 안내를 바탕으로 쉽게 정리했습니다.', small))

doc = SimpleDocTemplate(str(OUT), pagesize=A4, rightMargin=15*mm, leftMargin=15*mm, topMargin=14*mm, bottomMargin=14*mm, title='출산휴가 회사 비용 줄이는 쉬운 설명', author='Hermes')
doc.build(story, canvasmaker=NumberedCanvas)
print(OUT)
