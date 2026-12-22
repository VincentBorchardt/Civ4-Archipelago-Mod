# Helper Functions go here

import CvUtil
import CvGameUtils
import CvGameInterfaceFile
import CvEventInterface
from CvPythonExtensions import *

# globals
gc = CyGlobalContext()
normalGameUtils = CvGameInterfaceFile.GameUtils

## Formatting Helpers

def sanitizeCivText(szInput):
    """
    Escapes XML control characters so Civ 4's UI renderer doesn't truncate tooltips,
    and strips non-Latin1 characters that render as broken boxes in Python 2.4.
    """
    if not szInput:
        return ""

    szClean = str(szInput)
    szClean = szClean.replace("&", "&amp;")
    szClean = szClean.replace("<", "&lt;")
    szClean = szClean.replace(">", "&gt;")

    try:
        szClean = szClean.encode("latin-1", "ignore")
    except Exception:
        szClean = "".join([c for c in szClean if ord(c) < 128])

    return szClean


def getPriorityColorTag(iFlags):
    """
    Maps an Archipelago item classification bitfield to a Civ 4 RGBA color tag.
    Bitfield flags: 0 = Filler, 1 = Progression, 2 = Useful, 4 = Trap
    """
    if iFlags & 1:      # Progression (AF99EF)
        return u"<color=175,153,239,255>"
    elif iFlags & 2:    # Useful (6D8BE8)
        return u"<color=109,139,232,255>"
    elif iFlags & 4:    # Trap (EE0000)
        return u"<color=238,0,0,255>"
    else:               # Filler / 0 (00EEEE)
        return u"<color=0,238,238,255>"


def formatScoutedItemText(scoutTuple):
    """
    Formats the "(itemName) for (playerName)" string with priority color on the item name.
    Used by Great People, Wonders, and Techs.
    """
    szItemName = sanitizeCivText(scoutTuple[0])
    iFlags = scoutTuple[1]
    szPlayerName = sanitizeCivText(scoutTuple[2])

    szColorStart = getPriorityColorTag(iFlags)
    return u"%s%s</color> for %s" % (szColorStart, szItemName, szPlayerName)


def formatLocationTooltipBlock(scoutTuple):
    """
    Formats the full divider + "Archipelago Check: (itemName) for (playerName)" block.
    Used by Wonder and Tech hover tooltips.
    """
    szItemSummary = formatScoutedItemText(scoutTuple)
    return u"\n-----------\n<color=0,255,255,255>Archipelago Check:</color> %s" % szItemSummary

### CvGameInterface Helpers

def hasTechPrereqs(pTeam, buildingInfo):
    """Verifies AND-tech prerequisites for a building."""
    ePrereqTech = buildingInfo.getPrereqAndTech()
    if ePrereqTech != -1 and not pTeam.isHasTech(ePrereqTech):
        return False
    for i in range(gc.getNUM_BUILDING_AND_TECH_PREREQS()):
        eExtraTech = buildingInfo.getPrereqAndTechs(i)
        if eExtraTech != -1 and not pTeam.isHasTech(eExtraTech):
            return False
    return True


def passesBaseCityRules(pCity, pPlayer, eBuilding, buildingInfo, buildingClassInfo):
    """Checks duplicate-building, coastal, and global/player wonder instance limits."""
    # Already built in this city
    if pCity.getNumRealBuilding(eBuilding) > 0:
        return False

    # World Wonder global limit
    eBuildingClass = buildingInfo.getBuildingClassType()
    if buildingClassInfo.getMaxGlobalInstances() == 1:
        if gc.getGame().getBuildingClassCreatedCount(eBuildingClass) > 0:
            return False

    # National Wonder / Palace player limit
    if buildingClassInfo.getMaxPlayerInstances() == 1:
        if pPlayer.getBuildingClassCount(eBuildingClass) > 0:
            return False

    # Coastal check (Great Lighthouse, Colossus, Harbor, etc.)
    if buildingInfo.isWater():
        if not pCity.isCoastal(buildingInfo.getMinAreaSize()):
            return False

    return True