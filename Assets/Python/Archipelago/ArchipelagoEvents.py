from CvPythonExtensions import *
import CvUtil

import WidgetUtil

import ArchipelagoConnection
import ArchipelagoLocations
import ArchipelagoItems
import ArchipelagoData
import ArchipelagoHelpers
from ArchipelagoConstants import *

gc = CyGlobalContext()
localizer = CyTranslator()

AP_WIDGET_TYPE = None

def initArchipelagoWidgets():
    global AP_WIDGET_TYPE
    
    # 1. Inject a new, unique WidgetType string into the global engine enum pool.
    # This automatically registers it safely inside the engine's memory stack.
    AP_WIDGET_TYPE = WidgetUtil.createWidget("WIDGET_ARCHIPELAGO_GP_CHECK")
    
    # 2. Bind the new engine enum object straight to your custom tooltip callback handler.
    # Note: 'widget=AP_WIDGET_TYPE' explicitly names the keyword argument expected by BUG.
    WidgetUtil.setWidgetHelpFunction(widget=AP_WIDGET_TYPE, func=getArchipelagoButtonHover)

def onTechAcquired(argsList):
    """Fires whenever any player's team acquires a new technology."""
    #CyInterface().addImmediateMessage("In onTechAcquired", "")
    # Unpack the standard Civ 4 argument list for this event
    eTech, iTeam, iPlayer, bFirst = argsList
    
    # 1. We only care about the human player (usually ID 0)
    # Alternatively, check: if gc.getPlayer(iPlayer).isHuman():
    if not gc.getPlayer(iPlayer).isHuman():
        return

    ArchipelagoLocations.checkIfArchipelagoTech(eTech)


def onGameStart(argsList):
    """Fires once when a brand-new game is initiated (not triggered on loads)."""
    initArchipelagoWidgets()
    ArchipelagoData.loadData()
    ArchipelagoConnection.initialConnectToArchipelago()
    

def onLoadGame(argsList):
    """Fires every time an existing save file is loaded into memory."""
    initArchipelagoWidgets()
    ArchipelagoData.loadData()
    ArchipelagoConnection.initialConnectToArchipelago()


def onBeginPlayerTurn(argsList):
    iGameTurn, iPlayer = argsList
    pPlayer = gc.getPlayer(iPlayer)

    if not pPlayer.isHuman() or not ArchipelagoData.archipelagoResourcesanityEnabled:
        return

    pCapital = pPlayer.getCapitalCity()
    if pCapital is None or pCapital.isNone():
        return

    # Loop through all Bonus (Resource) types in the game (~30-40 items total)
    for iBonus in range(gc.getNumBonusInfos()):
        bonusInfo = gc.getBonusInfo(iBonus)
        szBonusType = bonusInfo.getType()  # e.g., "BONUS_GOLD"

        # Check if the player's Capital trade network has access to at least one of this resource
        if pCapital.hasBonus(iBonus):
            if szBonusType not in ArchipelagoData.archipelagoConnectedResources and szBonusType in LOCATION_TO_LOCATION_ID:
                ArchipelagoData.archipelagoConnectedResources.append(szBonusType)
                ArchipelagoLocations.sendLocationCheck(szBonusType)


def onEndPlayerTurn(argsList):
    """Fires at the absolute end of an individual player's turn phase."""
    iGameTurn, iPlayer = argsList
    # We only want to process incoming server checks at the end of the human's turn
    # This prevents the network loop from running on every single AI turn slice
    if gc.getPlayer(iPlayer).isHuman():
        if not ArchipelagoData.hasConnectedToArchipelago:
            ArchipelagoConnection.showPopup("Set Up Archipelago Connection Settings", "Go into the BUG Options (Alt+Ctrl+O) and enter in your connection information.")
        else:
            # Trigger your processing loop to fetch new network packets
            ArchipelagoItems.receiveItems()
            if not ArchipelagoData.isConnectedToArchipelago:
                ArchipelagoConnection.showPopup("Archipelago Connection Lost", "Check your settings and make sure the client is open and the server is up.")


def onCityBuilt(argsList):
    """Fires when a player settles a new city on a plot."""
    pCity = argsList[0]
    iPlayer = pCity.getOwner()
    pPlayer = gc.getPlayer(iPlayer)
    
    if pPlayer.isHuman():
        # Check if the player has deferred units waiting in their queue
        if len(ArchipelagoData.archipelagoDeferredUnits) > 0:
            # Loop through a shallow copy to prevent array mutation issues
            for itemName in list(ArchipelagoData.archipelagoDeferredUnits):
                ArchipelagoItems.grantUnit(itemName)
                
            # Clear the list completely now that everything spawned successfully!
            ArchipelagoData.archipelagoDeferredUnits = []


def onBuildingBuilt(argsList):
    """Fires when a building finishes construction inside any city."""
    pCity, eBuilding = argsList
    if pCity is None or pCity.isNone():
        return    
        
    iPlayerId = pCity.getOwner()
    pPlayer = gc.getPlayer(iPlayerId)

    if pPlayer is None or pPlayer.isNone() or not pPlayer.isHuman():
        return  
        
    buildingInfo = gc.getBuildingInfo(eBuilding)
    buildingClassInfo = gc.getBuildingClassInfo(buildingInfo.getBuildingClassType())
    szBuildingType = buildingInfo.getType()

    # Check if the newly completed building belongs to a mutually exclusive group
    if szBuildingType in MUTUALLY_EXCLUSIVE_BUILDINGS:
        competing_buildings = MUTUALLY_EXCLUSIVE_BUILDINGS[szBuildingType]

        for comp_type_str in competing_buildings:
            eCompBuilding = gc.getInfoTypeForString(comp_type_str)
            if eCompBuilding != -1 and pCity.getNumRealBuilding(eCompBuilding) > 0:
                # Safely dismantle the alternative building to enforce singular structure allocation rules
                pCity.setNumRealBuilding(eCompBuilding, 0)

    # Core state routing flag
    bIsValidLocationCheck = False
    szCheckLogPrefix = ""

    if szBuildingType not in LOCATION_TO_LOCATION_ID:
        return
    
    # 2. Check for World Wondersanity Pass
    if ArchipelagoData.archipelagoWorldWondersanityEnabled:
        if buildingClassInfo.getMaxGlobalInstances() == 1:
            # Exclude Holy Shrines and Corporation Headquarters
            if buildingInfo.getGlobalReligionCommerce() <= 0 and buildingInfo.getGlobalCorporationCommerce() <= 0:
                bIsValidLocationCheck = True
                #szCheckLogPrefix = "World Wonder Location Sent! Type: "

    # 3. Check for National Wondersanity Pass
    if ArchipelagoData.archipelagoNationalWondersanityEnabled and not bIsValidLocationCheck:
        # National Wonders have a strict player cap limit of exactly 1 instance per civ
        if buildingClassInfo.getMaxPlayerInstances() == 1 and szBuildingType != "BUILDING_PALACE":
            bIsValidLocationCheck = True
            #szCheckLogPrefix = "National Wonder Location Sent! Type: "
            
    # 4. Shared Execution: Transmit the check data smoothly across active sockets
    if bIsValidLocationCheck:
        #CyInterface().addImmediateMessage(szCheckLogPrefix + szBuildingType, "")
        ArchipelagoLocations.sendLocationCheck(szBuildingType)

def onCityAcquiredAndKept(argsList):
    """Fires when a player captures and keeps a city."""
    iOwner, pCity = argsList
    if not ArchipelagoData.archipelagoWorldWondersanityEnabled:
        return
    if pCity is None or pCity.isNone():
        return

    pPlayer = gc.getPlayer(iOwner)
    if pPlayer is None or pPlayer.isNone() or not pPlayer.isHuman():
        return

    for iBuilding in range(gc.getNumBuildingInfos()):
        if pCity.getNumRealBuilding(iBuilding) > 0:
            buildingInfo = gc.getBuildingInfo(iBuilding)
            szBuildingType = buildingInfo.getType()
            buildingClassInfo = gc.getBuildingClassInfo(buildingInfo.getBuildingClassType())

            if buildingClassInfo.getMaxGlobalInstances() == 1:
                if buildingInfo.getGlobalReligionCommerce() < 0 and buildingInfo.getGlobalCorporationCommerce() < 0:
                    if szBuildingType in LOCATION_TO_LOCATION_ID:
                        #CyInterface().addImmediateMessage("Captured World Wonder Location Sent! Type: " + szBuildingType, "")
                        ArchipelagoLocations.sendLocationCheck(szBuildingType)



def onVictory(argsList):
    iWinningTeam, eVictoryType = argsList

    iActivePlayer = gc.getGame().getActivePlayer()
    pPlayer = gc.getPlayer(iActivePlayer)

    if pPlayer.getTeam() == iWinningTeam:
        szVictoryTypeStr = gc.getVictoryInfo(eVictoryType).getType()
        victoryLocation = VICTORY_TRANSLATION_DICT.get(szVictoryTypeStr)

        if victoryLocation:
            # Look up the matching ArchipelagoData boolean flag dynamically
            szFlagAttr = VICTORY_TYPE_TO_DATA_FLAG.get(szVictoryTypeStr)
            bIsAllowed = False
            if szFlagAttr:
                bIsAllowed = getattr(ArchipelagoData, szFlagAttr, False)

            if bIsAllowed:
                messageDict = {"type": "Victory", "victoryType": victoryLocation}
                ArchipelagoConnection.sendAndReceiveData(messageDict, waitForRead=False)
                CyInterface().addImmediateMessage("Archipelago Victory Condition Sent! Type: " + victoryLocation, "")
            else:
                CyInterface().addImmediateMessage("Victory achieved (" + victoryLocation + "), but it is disabled in Archipelago settings.", "")


def onModNetMessage(argsList):
    iMessageId, iData1, iData2, iData3, iData4 = argsList
    
    if iMessageId != 9999: # Match our custom message ID
        return

    iPlayerId = iData1 # Player ID
    iUnitId = iData2   # Unit ID
    
    pPlayer = gc.getPlayer(iPlayerId)
    pUnit = pPlayer.getUnit(iUnitId)
    
    if pUnit and not pUnit.isNone():
        # Now run your logic safely!
        # Because we already validated in handleInput, this is guaranteed safe to commit.
        ArchipelagoLocations.executeGPArchipelagoBulb(pUnit)


def getArchipelagoButtonHover(eWidgetType, iData1, iData2, bOption):
    """
    BUG Callback handler. Returns the dynamic string shown to the player 
    when hovering over the Archipelago action icon, complete with multiworld item previews.
    """
    iActivePlayer = gc.getGame().getActivePlayer()
    pPlayer = gc.getPlayer(iActivePlayer)
    pUnit = pPlayer.getUnit(iData1)

    szUnitName = "Great Person"
    szLocationKey = ""

    if pUnit and not pUnit.isNone():
        # Get the standard description for the unit name (e.g., "Albert Einstein")
        szUnitName = gc.getUnitInfo(pUnit.getUnitType()).getDescription()

        # Reconstruct the base location string prefix (e.g., "UNITCLASS_SCIENTIST")
        eUnitClass = pUnit.getUnitClassType()
        szClassStr = gc.getUnitClassInfo(eUnitClass).getType()

        gc.getUnitClassInfo(gc.getUnitInfo(pUnit.getUnitType()).getUnitClassType()).getType()

        # --- LOOKUP LOGIC PASS ---
        # Look up which check number this specific unit object represents.
        iCheckIndex = ArchipelagoData.archipelagoGPChecks.get(szClassStr, 0) + 1
        if hasattr(pUnit, "archipelagoCheckIndex"):  # If you stamped it onto the object earlier
            iCheckIndex = pUnit.archipelagoCheckIndex

        szLocationKey = "%s_%d" % (szClassStr, iCheckIndex)  # Evaluates to e.g., "UNITCLASS_SCIENTIST_1"

    # 1. Grab the baseline multi-line text layout straight out of your XML dictionary
    szRawHoverText = localizer.getText("TXT_KEY_ARCHIPELAGO_GP_HOVER", (szUnitName,))

    szFormattedItem = "Unknown Item"
    if szLocationKey in ArchipelagoData.archipelagoLocationScouts:
        szFormattedItem = ArchipelagoHelpers.formatScoutedItemText(
            ArchipelagoData.archipelagoLocationScouts[szLocationKey]
        )

    szFinalHoverText = szRawHoverText.replace("Check Placeholder", szFormattedItem)


    return szFinalHoverText

