from enum import Enum


class DialogueReturnCode(Enum):
    NEW_GAME = -1
    PEDDLER_TRADE = 0
    FOUND_BODY = 1
    SENT_TO_SHED = 2
    TRANSFORMATION = 3
    ESCAPED_TO_WOODS = 4
