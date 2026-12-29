"""Convert written numerals only next to an explicit money or portion unit.

Never translate a menu name, session id, address or an isolated 'торт'.
"""
import re

ONES = {
    1:'один одну одна одной одного бир быр', 2:'два две двух еки екы эки', 3:'три трех уш',
    4:'четыре четырех торт', 5:'пять пяти бес', 6:'шесть шести алты',
    7:'семь семи жети', 8:'восемь восьми сегиз', 9:'девять девяти тогыз',
}
REST = {
    10:'десять десяти он', 11:'одиннадцать одиннадцати', 12:'двенадцать двенадцати',
    13:'тринадцать тринадцати', 14:'четырнадцать четырнадцати',
    15:'пятнадцать пятнадцати', 16:'шестнадцать шестнадцати', 17:'семнадцать семнадцати',
    18:'восемнадцать восемнадцати', 19:'девятнадцать девятнадцати',
    20:'двадцать двадцати жиырма',30:'тридцать тридцати отыз',40:'сорок сорока кырык',
    50:'пятьдесят пятидесяти елу',60:'шестьдесят шестидесяти алпыс',
    70:'семьдесят семидесяти жетпис',80:'восемьдесят восьмидесяти сексен',90:'девяносто девяноста токсан'
}
VALUES={word:value for value,names in {**ONES,**REST}.items() for word in names.split()}
DIGITS={word for word,n in VALUES.items() if n<10}
MULTIPLES={word for word,n in VALUES.items() if n%10==0 and (n>10 or word=="он")}
def group(words):
    return "(?:"+"|".join(sorted(words,key=len,reverse=True))+")"
UNIT=group(DIGITS)
CARDINAL=group(VALUES)
DECADE=group(MULTIPLES)
CONTEXT=re.compile(
    rf"\b({DECADE}\s+{UNIT}|{CARDINAL})\s+"
    r"(?:(тысяч(?:и|а|у|ей)?|тыс|мын(?:га|нан|дай|дык)?)(?:\s+(?:тенге(?:ге)?|тг))?\b"
    r"|(?=(?:порци\w*|штук\w*|дана\w*|адам\w*|киси\w*|конак\w*|человек\w*|гост(?:я|ей|ь))\b))"
)
FOLD=str.maketrans("әғқңөұүіһё", "агкноууихе")

def expand_numbers(raw):
    # Folding preserves indices in the original Cyrillic input. Leave punctuation,
    # case, language hints, decimal amounts and timestamps outside matches intact.
    folded=raw.lower().translate(FOLD)
    if len(folded)!=len(raw):return raw
    pieces=[];previous=0
    for match in CONTEXT.finditer(folded):
        n=sum(VALUES[w] for w in match[1].split())
        if not match[2] and n>50:continue
        start,end=match.span()
        # A Russian cake ('торт') is never multiplied by treating it as a count.
        if match[1]=='торт' and match[2] and match[2].startswith('тыс'):continue
        pieces.extend((raw[previous:start],str(n)+'к' if match[2] else str(n)+' '))
        previous=end
    return ''.join(pieces)+raw[previous:] if pieces else raw
