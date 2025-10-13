from enum import Enum

def get_enum_values(enum_class: type[Enum]):
    return [elem.value for elem in enum_class]

class AuthorPosition(str, Enum):
    FIRST = "first"
    MIDDLE = "middle"
    LAST = "last"

class DataUsageRequestType(str, Enum):
    FEASABILITY = "feasability"
    USAGE = "usage"
    CONTRACT = "contract"
    PROVISION = "provision"

class WorkshopType(str, Enum):
    WORKSHOP = "workshop"
    MEETING = "meeting"

class PresentationType(str, Enum):
    PRESENTATION = "presentation"
    KEYNOTE = "keynote"

class MedicalGuidelineLevel(str, Enum):
    S1 = "S1"
    S2E = "S2e"
    S2K = "S2k"
    S3 = "S3"

class MediaResonanceClassification(str, Enum):
    STRONG_POS = "strongly positive"
    POS = "positive"
    NEUTRAL = "neutral"
    NEG = "negative"
    STRONG_NEG = "strongly negative"
