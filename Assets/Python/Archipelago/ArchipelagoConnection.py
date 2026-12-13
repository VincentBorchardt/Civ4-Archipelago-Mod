import ArchipelagoConstants
from CvPythonExtensions import *
import CvUtil
from PyHelpers import *
from Popup import PyPopup

import BugOptions

import socket
import struct
import errno

import ArchipelagoData

# TODO NEED TO EVENTUALLY IMPLEMENT A SAFE UNPICKLER!!!
import __builtin__
import pickle
from StringIO import StringIO

# constants
gc = CyGlobalContext()
cyGame = CyGame()
cyMap = CyMap()
pyGame = PyGame()

popupHeader = "Tutorial"
popupMessage = "This is a Python tutorial.\n\nby Baldyr"

socket_to_archipelago = socket.socket()
socket_to_archipelago.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1) # enable address reuse

# TODO Use the message log for some of this stuff rather than PyPopup
def showPopup(header=popupHeader, body=popupMessage):
    modPopup = PyPopup()
    modPopup.setHeaderString(header)
    modPopup.setBodyString(body)
    modPopup.launch()

# TODO do I want to decouple sending and receiving?
# Manually doing a socket every time seems wasteful, but it's a later optimization
def sendAndReceiveData(messageDict, waitForRead=True):
    #global isConnectedToArchipelago, hasConnectedToArchipelago
    messagePickle = civ4_restricted_dumps(messageDict)

    socket_to_archipelago = socket.socket()  # instantiate
    socket_to_archipelago.settimeout(5.0)
    host = "127.0.0.1"  # as both code is running on same pc
    port = 5000  # socket server port number

    # OUTER TRY: Handles only the finally cleanup in Python 2.4
    try:
        # INNER TRY: Handles the execution and exception catching
        try:
            socket_to_archipelago.connect((host, port))  # connect to the server
            socket_to_archipelago.sendall(messagePickle)  # send message

            ArchipelagoData.isConnectedToArchipelago = True
            ArchipelagoData.hasConnectedToArchipelago = True
        
            # Save updates out to the registry memory loop instantly
            ArchipelagoData.saveData()

            if waitForRead:
                # 1. Read exactly 4 bytes to determine how big the oncoming payload actually is
                headerData = socket_to_archipelago.recv(4)
                if len(headerData) < 4:
                    raise IOError("Network stream disconnected before frame initialization could establish.")
        
                payloadSize = struct.unpack(">I", headerData)[0]
                
                # 2. Loop buffer collection until every single byte has arrived safely from the network
                receivedBuffer = ""
                while len(receivedBuffer) < payloadSize:
                    bytesToRead = payloadSize - len(receivedBuffer)
                    # Read either chunks of 4096 or remaining leftover bytes
                    chunk = socket_to_archipelago.recv(min(4096, bytesToRead))
                    if not chunk:
                        raise EOFError("Socket closed prematurely while collecting stream data buffers.")
                    receivedBuffer += chunk
                    
                # 3. Now that the byte stream is 100% complete, unpickling will NEVER throw an EOFError!
                if receivedBuffer:
                    data_dict = civ4_restricted_loads(receivedBuffer)
                    if isinstance(data_dict, dict) and "cmd" in data_dict:
                        return data_dict
                return None
                    
        except socket.timeout:
            is_connected_to_ap = False
            CyInterface().addImmediateMessage("AP Error: Connection timed out.", "")
            return None
            
        except socket.error, e:
            err_code = e[0]
            
            if err_code == errno.ECONNREFUSED:
                is_connected_to_ap = False
                CyInterface().addImmediateMessage("AP Error: Connection refused. Is the client open?", "")
                return None
                
            if err_code in (errno.EWOULDBLOCK, errno.EAGAIN, 10035):
                return None
                
            is_connected_to_ap = False
            CyInterface().addImmediateMessage("AP Network Error Code: " + str(err_code), "")
            return None
            
    finally:
        # This finally block is now legal because it only pairs with the outer try
        try:
            socket_to_archipelago.close()
        except Exception:
            pass

def initialConnectToArchipelago():
    if not ArchipelagoData.hasConnectedToArchipelago:
        showPopup("Set Up Archipelago Connection Settings", "Go into the BUG Options (Alt+Ctrl+O) and enter in your connection information.")
    else:
        server = BugOptions.getOption("Archipelago__ArchipelagoServer").getValue()
        username = BugOptions.getOption("Archipelago__ArchipelagoUsername").getValue()
        password = BugOptions.getOption("Archipelago__ArchipelagoPassword").getValue()
        connectToArchipelagoServer(server, username, password)
        if not ArchipelagoData.isConnectedToArchipelago:
            showPopup("Set Up Archipelago Connection Settings", "Go into the BUG Options (Alt+Ctrl+O) and enter in your connection information.")


def connectToArchipelagoServer(server, username, password):
    if server == "":
        showPopup("Connection Error", "Please enter a server name.")
        return
    if username == "":
        showPopup("Connection Error", "Please enter a slot name.")
        return
    # TODO Should check if all fields have any characters that will cause parsing errors
    # This maybe shouldn't be necessary once the BUG options screen works right
    BugOptions.getOption("Archipelago__ArchipelagoServer").setValue(server)
    BugOptions.getOption("Archipelago__ArchipelagoUsername").setValue(username)
    BugOptions.getOption("Archipelago__ArchipelagoPassword").setValue(password)

    messageDict = { "type":"Connect", "server":server, "username":username, "password":password }
    dataDict = sendAndReceiveData(messageDict)
    CyInterface().addImmediateMessage(str(dataDict), "")

    if dataDict is None:
        showPopup("Connection Error", "No packet received from connectToArchipelagoServer")
    elif dataDict.get("cmd") == "Connected":
        showPopup("Connected", "Successfully Connected")
        ArchipelagoData.setSettings(dataDict)
    else:
        showPopup("Connection Error", "Unexpected packet type: " + dataDict.get("cmd") + " in connectToArchipelagoServer")


class Civ4RestrictedUnpickler(pickle.Unpickler):
    def find_class(self, module, name):
        if module == "__builtin__" and name in ArchipelagoConstants.SAFE_CIV4_BUILTINS:
            return getattr(__builtin__, name)

        raise pickle.UnpicklingError("Global '%s.%s' is forbidden" % (module, name))


def civ4_restricted_loads(s):
    """Secure drop-in replacement for pickle.loads() in Civ 4 (Python 2.4)."""
    return Civ4RestrictedUnpickler(StringIO(s)).load()


def civ4_restricted_dumps(obj):
    """Serializes with Protocol 2 and validates against civ4_restricted_loads."""
    s = pickle.dumps(obj, 2)
    try:
        civ4_restricted_loads(s)
    except pickle.UnpicklingError, e:
        raise pickle.PicklingError(str(e))

    return s
