"""Recognize what a negative bulletin negates, before parsing lesson fields."""
import re
from scripts.vk_scope import outside_quotes

# These expressions identify the object of the negative assertion. They do
# not prove the prior version of the timetable or authorize its reinstatement.
CHANGE_NOUN = r'(?:перенос(?:а|е|ом|у|ы|ов)?|замен[ауыые]|изменени[еяй]|отмен[ауыые])'
NEGATIVE_PREDICATE = r'не\s+(?:буд(?:ет|ут)|состо(?:ится|ятся)|пройд[её](?:т|тся)|пройдут)'
WITHDRAWAL = (
    re.compile(r'\bотмен\w*\s+(?:(?:ранее|уже)\s+(?:объявленн\w*|опубликованн\w*)\s+|'
               r'(?:объявленн\w*|опубликованн\w*)\s+)?'+CHANGE_NOUN+r'\b',re.I),
    re.compile(r'\b'+CHANGE_NOUN+r'\b[^;!?\n]{0,180}?\b(?:'+NEGATIVE_PREDICATE
               +r'|отмен[её]н(?:[оыа])?|отменя(?:ется|ются)|аннулирован\w*|отозван\w*)\b',re.I),
    re.compile(r'\b'+NEGATIVE_PREDICATE+r'\s+(?:никаких\s+)?'+CHANGE_NOUN+r'\b',re.I),
)
DENIAL = re.compile(r'\bне\s+(?:(?:будет|будут|был[оиа]?)\s+)?'
                    r'(?:отмен[её]|отменя|отменил|перен[её]с|перенос|замен[её])\w*\b',re.I)
CONTRAST = re.compile(
    r'\b'+NEGATIVE_PREDICATE+r'\s+(?:проводиться\s+|проходить\s+)?'
    r'(?:(?:в|во)\s+(?:(?:прежн\w*|стар\w*|указанн\w*|первоначальн\w*|эт\w*)\s+)?'
    r'(?:аудитори\w*|ауд\.|корпус\w*|каб(?:\.|инет\w*))(?:\s|$)'
    r'|(?:на|во?)\s+(?:прежн\w*|исходн\w*|первоначальн\w*)\s+(?:врем\w*|дат\w*|пар\w*)\b)',
    re.I,
)

PLACE_FIRST = re.compile(
    r'\b(?:в|во)\s+(?:(?:прежн\w*|стар\w*|указанн\w*|первоначальн\w*|эт\w*)\s+)?'
    r'(?:аудитори\w*|ауд\.|корпус\w*|каб(?:\.|инет\w*))\s*'
    r'(?:№?\s*\d{3,5}[А-Яа-я]?\s*)?(?:,\s*)?'+NEGATIVE_PREDICATE+r'\b',re.I)


def negative_scope(text, header):
    """Return a review-only intent and the phrase that supports it."""
    for phrase in (text,header):
        syntax=outside_quotes(phrase)
        for pattern in WITHDRAWAL:
            if match:=pattern.search(syntax):
                return 'withdrawal',phrase[match.start():match.end()],'Отозвано изменение расписания, а не само занятие; требуется сверка'
        if match:=DENIAL.search(syntax):
            return 'denial',phrase[match.start():match.end()],'Отрицается отмена или перенос, а не проведение занятия; требуется сверка'
    syntax=outside_quotes(text)
    if match:=CONTRAST.search(syntax) or PLACE_FIRST.search(syntax):
        return 'limited_negation',text[match.start():match.end()],'Отрицается место или время занятия, а не само занятие; требуется сверка'
    return None
