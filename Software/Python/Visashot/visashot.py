#!/usr/bin/python3
"""visashot.py captures instruments screenshots over GPIB. Try ./visashot.py -h for help."""
import sys
import getopt
import subprocess
import time
import shutil
import os
import platform
import tempfile
import re
import logging
import pyvisa

# This python script captures screenshots from old Hewlett-Packard test &
# measurement instruments and saves the result as a normal image file
# (usually PNG but whatever ImageMagick supports is fine)
#
# For supported instruments see the model numbers arrays below.
#
# Version history:
# - 1.27: - Add support for HP-54616C, thanks to Hernán Freschi!
#         - Move platform detection to the capture function instead of main()
#         - Various beautifications and minor changes
# - 1.26: Add support for HP-8753x network analyzer (linux only, requires hp2xx)
# - 1.25: Fix HP-894xx signal analyzers
# - 1.24: Fix typo in code
# - 1.23: - Add support for 7 HP devices: 8590A, 8560A, 8561A/B and 8562A/B, 8563A
#         - Add support for the LeCroy 9300 oscilloscopes family (20+ instruments)
# - 1.22: - Improve handling of PRINT_DEVICES instruments
#         - Switch to IM v7 while keeping some compat with v6.
#         - Be robust against bad serial numbers in IDN string
#         - HP 5450/1xA/B scopes successfully tested
#         - Fix serial baud rate argument handling
#         - Automatic timeout calculation for serial devices
# - 1.21: - Fix broken debug logging
#         - Fix file error warning on 4396B
#         - Fix wrong backend help message
# - 1.20: - Fixes for E44xxB analyzers
# - 1.19: - Improve Windows compatibility
#         - Improve ImageMagick V7 compatibility
# - 1.18: - Support for 5460xA series oscilloscopes, 54620A logic analyzer and 83475B
#           lightwave communication analyzer
#         - Change argument name margin_width -> margin
#         - Minor code improvements
# - 1.17: - Allow pixel aspect ratio to be specified
#         - Stop using the return-to-local command as it can paralize the entire bus
#         - Code cleanup, as usual
# - 1.16: - Bug fixes and style improvements
#         - Don't crop menu section for HP-4396B & friends
#         - Scale, crop and margins are now all available for both PCL and bitmap devices
#         - Improve bitmap buffer capture for GPIB devices
#         - Cropping to content available on all formats
#         - Fix addition of borders for transparent colors
#         - Name changed to visashot, less generic and unique for pip
# - 1.15: - Add support for non-GPIB instruments
#         - Add support for HP54645A/D
#         - Add support for more HP54600 series scopes
# - 1.14: Return instrument to LOCAL after screenshot was taken
# - 1.13: Fix various bugs
# - 1.12: - Fix bug
#         - Python code improvements with PyLint
#         - Preliminary support for 89400 series of signal analyzers.
# - 1.11: - Add (tentative) compatibility with more instruments: 899x power meters,
#           5450/1x oscilloscopes and some PSA, ESA and VSA signal / spectrum analyzers
# - 1.10: - Single-pass processing of PCL buffers
#         - 5462x and 5464x scopes compatibility
# - 1.9: - Add debug mode (-g option)
#        - Add backend selection option
#        - Improvements with HP spectrum analyzers (85xx family)
#        - Add -I option to avoid spurious on-screen error messages
#        - Fix ImageMagick conversion on Windows
# - 1.8: Improve windows compatibility and recently added 85xx devices handling
# - 1.7: Add compatibility with spectrum/EMC analyzer series 8590E, 8590EM,
#        8590L and 8560E. Also Windows support.
# - 1.6: Code cleanup, improve model parsing. In addition to the classic
#        command-line invocation, the code can now also be imported in your
#        own scripts.
# - 1.5: Support for the 42xx and 43xx series impedance/network/material/PLL
#        analyzers
# - 1.4: Allow other visualization programs; allow running without specified
#        output file
# - 1.3: Code refactoring
# - 1.2: Fix typo in 54520A detection
# - 1.1: Auto-detection of instrument type
# - 1.0: First release
#
# Project page and contact:
#
#        https://damien.douxchamps.net/elec/visashot/
#
# Feel free to contribute patches, especially bugs fixes or if you
# have an instrument that requires different settings.
#
# Special thanks:
# - Ketut Wiadnyana for providing compatibility with the 85xx series of spectrum
#   and EMC analyzers
# - Wilko PA1WBU for a ton of help, comments and captured data regarding the same
#   85xx series as well as the 5462/4x series scopes.
# - Joshua Wright for inspiration regarding the E44xx screenshot capture
# - Gerry Hawkins for RS232 debugging and feature suggestions
# - Romain Grobéty for hp5460xA debug/tests
# - Mankan Gustafsson for testing, debugging and sharing code for E44xxB analyzers
# - Harke Smits for feedback and improvements with the HP8563E and HP8562A, as well as 8753x network analyzers.
# - Andreas Tobler for tests and pics of the 8590A and support for our first non HP devices (LeCroy 9300 scopes)
# - KE5FX on EEVBlog forums for HP894xx support and testing
#
# This file can be executed from the command line or imported in your own scripts.
# Command line example:
# $> ./visashot.py -d 7 -o screenshot.png
# Python example:
# >>> import pyvisa
# >>> import visashot
# >>> gpib = pyvisa.ResourceManager('@py')
# >>> instrument = gpib.open_resource("GPIB0::7::INSTR")
# >>> visashot.capture(instrument, "screenshot.png", margin = 10)
#
# (c) 2022-2025 Damien Douxchamps

VERSION = "1.27, 2025-10-07"

# Supported instruments' model numbers:
# PCL:
SYSTEM_PRINT_DEVICES = [ "53310A", "8990A", "8991A", "8992A" ]
PRINTQ_DEVICES = [ "54542A", "54540A", "54522A", "54520A", "54621A",
                   "54621D", "54622A", "54622D", "54624A", "54641A",
                   "54641D", "54642A", "54642D", "54501A", "54503A",
                   "54504A", "54505A", "54505B", "54506B", "54510A",
                   "54510B", "54512B", "54600B", "54601B", "54602B",
                   "54603B", "54610B", "54615B", "54616B", "54600A",
                   "54601A", "54602A", "54620A", "83475B" ]
PRINT_DEVICES = [ "8591E", "8593E", "8594E", "8595E", "8596E",
                  "8591EM", "8593EM", "8594EM", "8595EM", "8596EM",
                  "8590L", "8592L", "8560E", "8561E", "8562E",
                  "8563E", "8564E", "8565E", "8561A", "8562A",
                  "8562B", "8560A", "8561B", "8563A", "8590A" ]
# Support for PCLColor
PRINTQ_PCLCOLOR_DEVICES = [ "54616C" ]
# TIFF:
PRINTQ_TIFF_DEVICES = [ "54645A", "54645D" ]
SAVDTIF_DEVICES = [ "4396B", "4395A", "4291A", "4291B", "4294A", "4352B", "4286A" ]
HCOPY_DEVICES = [ "89441A", "89440A", "89410A", "89441V", "89450A", "89451A" ]
# GIF:
MMEM_STOR_SCR_DEVICES = [ "E4440A", "E4443A", "E4445A", "E4446A", "E4447A",
                          "E4448A", "E4401B", "E4402B", "E4403B", "E4404B",
                          "E4405B", "E4407B", "E4408B", "E4411B", "E4406A" ]
# HPGL: (linux only for the moment)
OUTPPLOT_DEVICES = [ "8753A", "8753B", "8753C", "8753D", "8753E", "8753ES", "8753ET" ]
# Note: 8753E(S/T) are LCD-based and support both outpplot and outpprin. The latter command
#       outputs raster graphics and better suited for Visashot, but a sample output is needed.

# LECROY (TIFF):
LECROY_SCDP_DEVICES = [ "9304A", "9304AM",
                        "9310A", "9310AM", "9310AL",
                        "9314A", "9314AM", "9314AL",
                        "9320",
                        "9324",
                        "9350A", "9350M", "9350AM", "9350AL",
                        "9354A", "9354M", "9354AM", "9354AL", "9354TM",
                        "9361",
                        "9362",
                        "9370", "9370M", "9370L",
                        "9374", "9374M", "9374L" ]


DEBUG = False
IMAGE_MAGICK_BINARY = None

def _platform_dependent_settings():

    global IMAGE_MAGICK_BINARY
    # ImageMagick can be problematic on windows so we need to detect the platform and act accordingly
    # https://stackoverflow.com/questions/3060205/error-invalid-parameter-fom-imagemagick-convert-on-windows

    # Don't scan again if we already have the binary name
    if IMAGE_MAGICK_BINARY is not None:
        return True

    my_os = platform.system() # Linux, Windows,...
    logging.debug("Platform is %s", my_os)
    if my_os == 'Windows':
        IMAGE_MAGICK_BINARY = 'magick'
    else: # for linux and others we try to keep v6 compatibility with 'convert'
        if shutil.which("magick") is not None:
            IMAGE_MAGICK_BINARY = 'magick'
        elif shutil.which("convert") is not None:
            IMAGE_MAGICK_BINARY = 'convert'
        else:
            logging.error("Could not find ImageMagick on this system, not performing image conversion.")
            IMAGE_MAGICK_BINARY = None
            return False

    logging.debug("Using '%s' as ImageMagick convert utility", IMAGE_MAGICK_BINARY)

    return True


##############################################
#          Model string extraction
##############################################


def _scan_model_string(instr, command):

    try:
        # Here we could use instr.query() but this automatically uses ascii decoding
        # and will throw an exception if any non-ascii characters are present. This
        # situation can happen if the instrument IDN string contains the serial number
        # and the latter contains garbage data due to low battery or after a battery
        # changing operation. To be robust against such cases we use our own string
        # decoding.
        instr.write(command)
        id_string = instr.read_raw().decode("ascii", errors='ignore').rstrip()
        logging.debug("Instrument ID string using '%s' : %s", command, id_string)
    except pyvisa.errors.VisaIOError as exception:
        logging.debug("Could not get answer from '%s' command: %s", command, str(exception))
        return None

    if id_string == "":
        logging.warning("Could not get ID string with '%s', will have to try another command", command)
        return None

    # Some older instruments return their GPIB address or another numerical value like level/frequency
    # instead of an empty string. Examples: "2.345E9", "7", "-20.00",...
    # At this point a normal ID string still contains manufacturer etc so this is a good filter even for model number.
    numerical = True
    try:
        float(id_string)
    except ValueError:
        numerical = False

    if id_string == "" or numerical: # if purely numerical, the command failed
        logging.debug("'%s' returned bad value '%s', will have to try another command", command, id_string)
        return None

    # Split & strip
    id_parts = id_string.split(",")
    if len(id_parts)>2: # We check for >2 because some instruments just return model+options, e.g. HP8562A,001
        id_string = id_parts[1]
    else:
        id_string = id_parts[0]
    id_string = id_string.strip()

    # Remove "HP" if present
    if id_string[0:2].upper() == "HP":
        id_string = id_string[2:]

    # Split again using spaces, for the "8935 CDMA Cellular/PCS"
    id_parts = id_string.split(" ")
    id_string = id_parts[0]

    return id_string.strip(" -") # re-strip just in case, including hyphens


def _get_model(instr, invert_order):

    if invert_order:
        model = _scan_model_string(instr, "ID?")
        if model is None:
            model = _scan_model_string(instr, "*IDN?")
            if model is not None:
                # The second command worked. We now need to clear errors from the first command.
                if model in SAVDTIF_DEVICES:
                    # Needs testing, see https://edadocs.software.keysight.com/kkbopen/how-can-i-clear-an-error-message-shown-on-the-display-of-the-4294a-4395a-4396b-by-using-gpib-command-588276626.html
                    instr.write("KEY 18")
                elif model in SYSTEM_PRINT_DEVICES:
                    instr.write("*CLS") # effectively clears errors for HP-53310A

    else:
        model = _scan_model_string(instr, "*IDN?")
        if model is None:
            model = _scan_model_string(instr, "ID?")
            if model is not None:
                # The second command worked. We now need to clear errors from the first command.
                if model in PRINT_DEVICES:
                    # If *IDN? failed the instrument display will show some errors that will end up being printed.
                    # So we clear errors first here to avoid that. CLS and/or CMDERRQ have to be tested.
                    # However these commands are not very standard and depend on the instrument so they may have to go...
                    #instr.query("CMDERRQ") # this should also clear the errors buffer.
                    #instr.write("CLS") # this clears the status byte (errors too)
                    instr.query("STB?") # this reads then clears the the status byte. Effective for SRQ message error on HP8595E
                    instr.query("ERR?") # This seems to help for 8563E and similar instruments.

    if model is None:
        logging.error("Could not get answer from both *IDN? and ID? command. Aborting.")
        sys.exit()

    logging.debug("Instrument model: %s", model)

    return model


##############################################
#             Buffer reading
##############################################


def _read_buffer_raw_gpib(instrument):

    logging.debug("GPIB read buffer")
    # GPIB returns an empty buffer when done so no need of timeouts
    buffer = b''
    # instrument.chunk_size = 2000 # debug use only

    while True:
        instrument.write("READ?")
        captured = instrument.read_raw()
        logging.debug("First packet bytes: %s ...", captured[:12])
        if captured[0:1] != b'#':
            logging.error("Bad packet header '%s'", captured[0:1])
            return None
        data_start = int(captured[1:2])+2
        length = int(captured[2:data_start])
        logging.debug("Packet length: %d", length)
        if length == 0 or len(captured) == 0:
            # the last packet is of zero size, indicating the end of the image
            break
        buffer = buffer + captured[data_start:-1] # -1 because \n at the end of each packet

    logging.debug("Done capturing GPIB buffer")

    return buffer


def _read_hcopy_bitmap(instrument):

    logging.debug("Reading HCOPY bitmap")

    hdr = instrument.read_bytes(2) # b'#' + b'<digit>'
    if hdr[0] != ord('#') or not chr(hdr[1]).isdigit():
        raise RuntimeError(f"Bad preamble: {hdr!r}")

    n = int(chr(hdr[1])) # how many ASCII digits follow
    len_s = instrument.read_bytes(n).decode('ascii') # payload length
    length = int(len_s)
    buffer = instrument.read_bytes(length)

    instrument.read_bytes(1) # trailing \n

    if DEBUG:
        with open('screen.tif','wb') as f: # save a local copy of captured .tif file in debug mode
            f.write(buffer)

    return buffer


def _read_buffer_raw_single_query(instrument):

    logging.debug("Read buffer with single query")

    data = instrument.query_binary_values(":MMEM:DATA? 'R:SCRNSHOT.GIF'", is_big_endian=True, datatype='c')
    return b''.join(data)


def _read_buffer_raw_serial(instrument):

    logging.debug("Serial read buffer")
    # Serial capture requires to capture a timeout error in order to terminate
    start_time = time.time()
    bytes_buffer = []

    while True:
        instrument.write("READ?")
        try:
            captured = instrument.read_raw()
            # The #xyyyyyyMM header needs to be trimmed before 'MM'
            # The meaning of #x (e.g. #8 or #6) is that the next 6 or 8 numbers are the size of the packet we are getting.
            logging.debug("Captured length: %d", len(captured))
            if captured[0:2] == b"#8": # skip the size if it is supplied. But what if the image data starts with #8?
                logging.debug("First packet bytes: %s ...", captured[:12])
                data_start_point = int(captured[1:2])+2
                length = int(captured[2:data_start_point])
                logging.debug("Packet length: %d", length)
                captured = captured[data_start_point:] # remove header
            bytes_buffer.append(captured)
            d_t = time.time() - start_time
            logging.debug("%.1fs: %s", d_t, bytes_buffer)
        except pyvisa.errors.VisaIOError:
            d_t = time.time() - start_time
            logging.debug("%.1fss: Timeout during read_raw()", d_t)
            break

    # buffer post-processing
    buffer = b''.join(bytes_buffer)
    buffer = buffer[:-1] # -1 because \n at the end
    logging.debug("Final buffer length: %d", len(buffer))

    return buffer


def _cleanup_local_temp_file(instrument, model):

    logging.debug("Removing screenshot file from instrument if needed...")
    if model in SAVDTIF_DEVICES:
        val = int(instrument.query("FSIZE? \"scrnshot_T\""))
        if val > 0:
            instrument.write("PURG \"scrnshot_T\"")
    elif model in HCOPY_DEVICES:
        instrument.write("MMEM:DEL 'RAM:scrnshot.tif'")
    elif model in MMEM_STOR_SCR_DEVICES:
        instrument.write(":MMEM:DEL 'R:SCRNSHOT.GIF';*CLS")


def _read_bitmap_buffer(instrument, model):

    if model not in HCOPY_DEVICES:
        # Not needed on 89410A since we init the RAM disk each time and causes error message and beep if file is not already there
        _cleanup_local_temp_file(instrument, model) # cleanup pre-existing screenshot files just in case

    logging.debug("Setting TIFF buffer in instrument...")
    if model in SAVDTIF_DEVICES:
        instrument.write("STODMEMO") # save temporary file to memory
        instrument.write("PRIC") # for color, PRIS for nonochrome
        instrument.write("PRICVARI") # display colors, PRICFIXE for print colors
        #instrument.write("COPT ON") # never worked :/
        instrument.write("PRSOFT ON") # softkeys menus ON, works but only sometimes?
        instrument.write("SAVDTIF \"scrnshot\"") # save to memory
        file_size = int(instrument.query("FSIZE? \"scrnshot_T\""))
        while file_size < 1000:
            logging.debug("Screenshot not ready yet, waiting a bit...")
            time.sleep(0.1)
            file_size = int(instrument.query("FSIZE? \"scrnshot_T\""))
        logging.debug("File size: %d", file_size)
        instrument.write("ROPEN \"scrnshot_T\"") # open file for reading
    elif model in HCOPY_DEVICES:
        instrument.write("MMEM:INIT 'RAM:', DOS, 500000; *WAI") # Default RAM disk is only 64K, not big enough for 180K+ TIFF file
        instrument.write("MMEM:MSIS 'RAM:'")
        instrument.write("HCOPY:DEST 'MMEM'") # GPIB for direct printing to port, but this requires instrument to be master?
        instrument.write("HCOPY:DEV:LANG TIFF")
        instrument.write("MMEM:NAME 'RAM:scrnshot.tif'")
        instrument.write("HCOPY:DEV:COL ON")
        instrument.write("HCOPY:IMMEDIATE; *WAI") # actual screenshot.
        instrument.write("MMEM:DATA? 'RAM:scrnshot.tif'")
        # This may work for direct printing to GPIB bus instead:
        # instrument.write("HCOPY:DEST 'GPIB'")
        # instrument.write("HCOPY:DATA?")
    elif model in PRINTQ_TIFF_DEVICES:
        instrument.write("PRINT? TIFF") # HIRes,TIFF could also be used
    elif model in MMEM_STOR_SCR_DEVICES:
        instrument.write(":MMEM:STOR:SCR 'R:SCRNSHOT.GIF'") # save to memory
    else:
        logging.error("Unsupported instrument")

    logging.debug("Reading bitmap buffer")
    if "Serial" in instrument.__str__():
        bitmap = _read_buffer_raw_serial(instrument)
    elif model in MMEM_STOR_SCR_DEVICES: # for these devices we need a single query instead of a read+write combination
        bitmap = _read_buffer_raw_single_query(instrument)
    elif model in HCOPY_DEVICES:
        bitmap = _read_hcopy_bitmap(instrument)
    else:
        bitmap = _read_buffer_raw_gpib(instrument)

    _cleanup_local_temp_file(instrument, model)

    return bitmap


def _read_buffer_file(filename):

    try:
        logging.debug("Reading input buffer from %s", filename)
        with open(filename, mode='rb') as file:
            buffer = file.read()
            return buffer
    except EnvironmentError as exception:
        logging.error("Could not open input file: %s", str(exception))
        return None


def _read_buffer(instr, model, manual_timeout):

    # Transferring large image data blocks can take a bit more time than usual VISA replies
    # so we need a longer timeout. This can also depend on the bus type and speed.
    previous_timeout = instr.timeout
    if manual_timeout:
        instr.timeout = manual_timeout
        logging.debug("Timeout manually set to %d ms", instr.timeout)
    else:
        if "Serial" in instr.__str__():
            # minimum * 9 would be enough (8 bits + 1 start bit) but we use 12 for safety.
            instr.timeout = instr.chunk_size * 12 * 1000 / instr.baud_rate
        elif model in PRINT_DEVICES:
            instr.timeout = 25000 # This seems to be necessary for some 85xx/86xx devices.
        else: # GPIB. TODO: handle TCPIP and other devices as well.
            instr.timeout = 10000 # was 5000, but more required for E44xx instruments
        logging.debug("Timeout automatically set to %d ms", instr.timeout)

    logging.debug("Reading buffer...")

    if model in SAVDTIF_DEVICES or model in HCOPY_DEVICES or model in PRINTQ_TIFF_DEVICES or  model in MMEM_STOR_SCR_DEVICES:
        logging.debug("Using read_bitmap_buffer...")
        buffer = _read_bitmap_buffer(instr, model)
    else:
        # Send the appropriate screenshot command
        if model in SYSTEM_PRINT_DEVICES:
            logging.debug("Using SYSTEM:PRINT?...")
            instr.write("SYSTEM:PRINT?")
        elif model in PRINTQ_DEVICES:
            logging.debug("Using PRINT?...")
            instr.write("PRINT?")
        elif model in PRINTQ_PCLCOLOR_DEVICES:
            logging.debug("Using PRINT? PCLColor...")
            instr.write("PRINT? PCLColor") # "HiRes,PCLColor" could work as well
        elif model in PRINT_DEVICES:
            logging.debug("Using PRINT...")
            instr.write("PRINT")
        elif model in LECROY_SCDP_DEVICES:
            logging.debug("Using LeCroy SCDP...")
            instr.write("HCSU DEV, TIFF, PORT, GPIB, PSIZE, A5")
            instr.write("SCDP")
        elif model in OUTPPLOT_DEVICES:
            logging.debug("Using OUTPPLOT...")
            instr.write("OUTPPLOT")
        else:
            buffer = None
            print("Unsupported instrument '" + model + "'. Aborting.")
            sys.exit()
        # Read data from instrument
        pause_s = False
        if pause_s is not False:
            logging.debug("Pausing %f s before reading", pause_s)
            time.sleep(pause_s)
        time_ns = time.time_ns()
        buffer = instr.read_raw()
        delta_ns = time.time_ns() - time_ns
        baud_measured = (len(buffer)*9)/(delta_ns/1000000000)
        kbps_measured = (len(buffer)*8)/(delta_ns/1000000)
        # read_raw handles multiple read requests internally if buffer size
        # is larger than the chunck size (default 20480 bytes)
        logging.debug("Captured buffer: %d bytes in %d ms (%d bds, %d kbps)",
                      len(buffer), delta_ns / 1000000, baud_measured, kbps_measured)

    # restore previous/normal timeout
    instr.timeout = previous_timeout

    return buffer


##############################################
#            Buffer decoding
##############################################


def _merge_color_buffers_to_gray(buffers, width, height):

    # We need to decode bit by bit into an indexed grayscale image (for now, IM will change that later)
    # We have a 3-bit per pixel image, so 8 levels per pixels, hence we jump 32 per level for 8 bit coverage.
    p = 0
    j = 0
    height = int(height/3)
    logging.debug("Grayscale image size: %d %d", width * 8, height)
    gray = bytearray(width * 8 * height)

    while j < height:
        i = 0
        while i < width:
            b0 = buffers[0][j * width + i]
            b1 = buffers[1][j * width + i]
            b2 = buffers[2][j * width + i]
            k = 0
            while k < 8:
                val = ((b0>>(7-k))&0x1) + ((b1>>(7-k))&0x1) * 2 + ((b2>>(7-k))&0x1) * 4
                gray[p] = val * 32 # max is 7 (3 bits) so we boost by 5 bits to get a more legible image (0-224)
                p = p + 1
                k = k + 1
            i = i + 1
        j = j + 1

    return gray, width, height


def _merge_color_buffers(buffers, width, height, invert):

    # We need to decode bit by bit into an indexed grayscale image (for now, IM will change that later)
    # We have a 3-bit per pixel image, so 8 levels per pixels, hence we jump 32 per level for 8 bit coverage.
    # This only allows a limited number of colors (white, black, red, green, blue, cyan, yellow, purple).
    # Some PCL outputs may have indexed color but we don't support that.
    p = 0
    j = 0
    height = int(height/3)
    logging.debug("Color image size: %d %d", width * 8, height)
    color = bytearray(width * 8 * height * 3)

    while j < height:
        i = 0
        while i < width:
            b0 = buffers[0][j * width + i]
            b1 = buffers[1][j * width + i]
            b2 = buffers[2][j * width + i]
            k = 0
            while k < 8:
                color[p]   = ((b0>>(7-k))&0x1) * 255
                color[p+1] = ((b1>>(7-k))&0x1) * 255
                color[p+2] = ((b2>>(7-k))&0x1) * 255
                p = p + 3
                k = k + 1
            i = i + 1
        j = j + 1

    if invert:
        p = width * 8 * height * 3 - 1
        while p>=0:
            color[p] = 255 - color[p]
            p = p - 1

    return color, width, height


def _extract_pcl_buffer(buffer):

    i = 0
    stage = 0
    buffer_length = len(buffer)
    output_buffer = [ bytearray(), bytearray(), bytearray() ]
    stride = None
    width = 0
    height = 0
    color = False
    invert = False
    field = 0

    while i < buffer_length:
        # Every section (header, line, etc) starts wit 0x1B2A
        if buffer[i] != 0x1B or buffer[i+1] != 0x2A:
            i = i + 1
            continue

        if stage == 0: # ========== header ==========

            if buffer[i + 2] != 0x72: # 'r'
                logging.debug("Ignored header type %c", buffer[i+2])
                i = i + 3
                continue
            got_A = buffer[i + 3] == 0x41
            got_1A = buffer[i + 3] == 0x31 and buffer[i + 4] == 0x41
            got_3U = buffer[i + 3] == 0x33 and buffer[i + 4] == 0x55 # hp8563e
            got_0A = buffer[i + 3] == 0x30 and buffer[i + 4] == 0x41 # hp54616c
            if got_A or got_1A or got_3U or got_0A: # not sure if this is a good criteria for color
                if got_3U or got_0A:
                    logging.debug("Color PCL detected")
                    color = True
                    if got_0A: # 54616c requires inversion
                        invert = True
                else:
                    logging.debug("Monochrome PCL detected")
                stage=1 # end of header
                i = i + 4
                logging.debug("End of header reached")
                continue

            # read stride
            pos = i + 3
            k = 0
            while buffer[pos + k] != 0x53 and (buffer[pos + k] != 0x1B and buffer[pos + k + 1] != 0x2A): # 'S' or next segment of header
                k = k + 1
            if buffer[pos + k] == 0x53:
                stride = int(buffer[pos : pos + k])
                logging.debug("Stride found: %d", stride)
                i = pos + k + 1
            else:
                i = pos + k # stride not available, skip

        elif stage == 1: # ========== image rows ==========

            if buffer[i + 2] != 0x62: # 'b'
                if buffer[i + 2] == 0x72 and (buffer[i + 3] == 0x42 or buffer[i + 3] == 0x62): # 'rB' or 'rb'
                    stage = 2
                    break # end of image
                logging.debug("Unknown tag @ %d : 0x%x 0x%x, skipped", i, buffer[i + 2], buffer[i + 3])
                i = i + 3
                continue

            # read width
            k = 0
            pos = i + 3
            while buffer[pos + k] != 0x57 and buffer[pos + k] != 0x56: # 'W', or 'V' for color lines
                k = k + 1
            if buffer[pos] == 0x30 and buffer[pos + 1] == 0x6D: # '0' and 'm'
                # This row header format (0m128) is found on hp 5462/4x scopes.
                # We don't care about the '0m' so we skip it to get the row size.
                this_line_width = int(buffer[pos + 2 : pos + k])
            else:
                this_line_width = int(buffer[pos : pos + k])
            if width == 0 and this_line_width != 0: # first time we get the width, save its value
                width = this_line_width
                logging.debug("Image width calculated: %d", width * 8)
                if stride is not None: # stride is not always available, e.g. with 85(6|9)x analyzers
                    if width > stride/8:
                        width = int(stride/8)
                        logging.debug("Image width after correction for stride: %d", width * 8)

            i = pos + k + 1

            # For some color images we get a "W" line of length 0 after each triplet of "V" lines.
            # We can ignore those "W" lines in that case.
            if this_line_width > 0:
                output_buffer[field] += buffer[i:i+width]
                i = i + width
                height = height + 1
                if color:
                    field = (field + 1) % 3 # switch color fields so we have a planar RGB output

    if color:
        output_buffer, width, height = _merge_color_buffers(output_buffer, width, height, invert)
    else:
        output_buffer = output_buffer[0]

    width = width * 8 # output real pixel size

    return output_buffer, width, height, color


##############################################
#   ImageMagick post-processing and output
##############################################


def _execute_imagemagick(command_array):

    logging.debug("ImageMagick command: '%s'", " ".join(command_array))
    stdout, stderr = subprocess.Popen(command_array, stdout=subprocess.PIPE, stderr=subprocess.PIPE).communicate()
    stdout = stdout.decode("ascii")
    stderr = stderr.decode("ascii")
    if stdout:
        logging.debug("ImageMagick %s output: %s", command_array[0], stdout)
    if stderr:
        logging.debug("ImageMagick %s error: %s", command_array[0], stderr)

    return stdout


def _post_processing(filename, trim, margin, scale, recolor, foreground_color, background_color):

    if recolor:
        base_fg = "#000000" # as found in the PCL file
        base_bg = "#FFFFFF" # as found in the PCL file

        # If foreground color is the base background then we lose all the picture, so we invert the image first
        if foreground_color == base_bg:
            logging.debug("Pre-inverting image")
            _execute_imagemagick([IMAGE_MAGICK_BINARY, '-negate', filename, filename])
            base_fg, base_bg = base_bg, base_fg

        logging.debug("Setting foreground and background colors")
        # The command is also more complicated than it should because it has to work on mutliple platforms
        #    and for various IM versions (Windows has been a pain here.)
        _execute_imagemagick([IMAGE_MAGICK_BINARY, filename, '-depth', '1', '-monochrome', '-colors', '2',
                              '-type', 'bilevel', '-define', 'colorspace:auto-grayscale=false', '-colorspace',
                              'RGB', '-channel', 'rgba', '-fuzz', '0%', '-fill', foreground_color, '-opaque',
                              base_fg, '-fill', background_color, '-opaque', base_bg, '-define',
                              'png:color-type=6', filename])

    # First we extract the color of the corner to define the background color
    # We do this before trimming since trimming may bring content in the corners
    # TODO: we may need to sample more than just one corner...
    if margin > 0:
        background_color = _execute_imagemagick([IMAGE_MAGICK_BINARY, filename, '-format', '"%[hex:u.p{0,0}]"', "info:"])
        background_color = "#" + str(background_color[1:-1]) # need to strip the quotes
        logging.debug("Autodetected corner / background color: %s", "\"" + str(background_color) + "\"")

    # Trim if needed
    if trim:
        logging.debug("Trimming bitmap image...")
        _execute_imagemagick([IMAGE_MAGICK_BINARY, filename, '-trim', filename])

    # Add margins if needed
    if margin > 0:
        logging.debug("Adding margins (%d pixels)", margin)
        _execute_imagemagick([IMAGE_MAGICK_BINARY, '-background', 'transparent', '-bordercolor',
                              background_color, filename, '-compose', 'Copy', '-border', str(margin), filename])

    # Scale if needed
    if scale:
        logging.debug("Scaling for %s pixel ratio", scale)
        values = scale.split(":")
        if len(values) != 2:
            logging.error("Aspect ratio string must be x:y with x and y integers. Not performing aspect ratio compensation.")
            return
        try:
            values[0] = int(values[0])
            values[1] = int(values[1])
            aspect_string = str(values[0] * 100) + "%x" + str(values[1] * 100) + "%"
        except Exception:
            logging.error("Aspect ratio string must be x:y with x and y integers. Not performing aspect ratio compensation.")
            return

        _execute_imagemagick([IMAGE_MAGICK_BINARY, filename, '-scale', aspect_string, filename])


def _save_to_pgm(filename, width, height, color, buffer):

    logging.debug("Saving to PGM/PPM '%s'", filename)
    with open(filename, 'wb') as file:
        if color:
            header = "P6\n" + str(width) + " " + str(height) + " 255\n"
        else:
            header = "P4\n" + str(width) + " " + str(height) + "\n"
        file.write(header.encode("ascii"))
        file.write(buffer)


def _save_to_bitmap(filename, buffer):

    logging.debug("Saving to bitmap '%s'", filename)
    with open(filename, 'wb') as file:
        file.write(buffer)


def _convert_hpgl_to_tiff(input_filename, output_filename):
    if shutil.which('hp2xx') is None:
        logging.error("Please install the 'hp2xx' conversion tool; it is required for HPGL instruments.")
        return False

    command_array = ['hp2xx', '-m', 'tiff', '-f', output_filename, input_filename]
    logging.debug("hp2xx command: '%s'", " ".join(command_array))
    stdout, stderr = subprocess.Popen(command_array, stdout=subprocess.PIPE, stderr=subprocess.PIPE).communicate()
    stdout = stdout.decode("ascii")
    stderr = stderr.decode("ascii")
    if stdout:
        logging.debug("hp2xx %s output: %s", command_array[0], stdout)
    if stderr:
        logging.debug("hp2xx %s error: %s", command_array[0], stderr)

    return True


##############################################
#                Help pages
##############################################


def _show_help():
    print("")
    print("Visashot is a python script that grabs a screenshot of your favourite test gear,")
    print("especially heavy and old iron, a.k.a. boat anchors. More information can be found on the")
    print("webpage: https://damien.douxchamps.net/elec/visashot/ Feel free to get in touch")
    print("via email (address on the website) or on the EEVBlog forums.")
    print("")
    print("Usage:    visashot.py <options>")
    print("")
    print("Options:")
    print("")
    print("Instrument:")
    print("  -d <int>: Device ID on the GPIB bus. Default: 1")
    print("  -i <int>: GPIB bus ID. Default: 0")
    print("  -s <str>: The full address string, useful for other busses (serial,...)")
    print("            See https://pyvisa.readthedocs.io/en/latest/introduction/names.html")
    print("  -r <int>: Set baudrate used by visashot to talk to serial devices. For setting the")
    print("            instrument's baudrate refer to its manual.")
    print("  -B <str>: Backend selection string. Use pyvisa-info to get a list of available backends.")
    print("            Try 'py' (the python backend) if you have issues with other backends.")
    print("  -I      : Start with 'ID?' instead of the more common '*IDN?' to identify the device.")
    print("            This can help removing spurious on-screen error messages for older devices that")
    print("            use the 'ID?' command to identify themselves.")
    print("  -T <int>: Instrument timeout in milliseconds. This is normally set automatically but may")
    print("            may require adjustment with some instruments.")
    print("Output:")
    print("  -o <str>: Output filename. The extension determines the format (png, ppm, gif...)")
    print("  -x <str>: Open screenshot in the supplied program, e.g. xv, gimp, display...")
    print("  -m <int>: Extra image margin in pixels. Default: 4")
    print("  -p <str>: Compensation for pixel aspect ratio of CRT devices. The aspect ratio should be")
    print("            supplied as a string like '2:3' or '4:5'. Image is scaled up accordingly.")
    print("  -t      : Trim to valid display area.")
    print("  -c      : Change the foreground and background colors. Default colors are CRT-green.")
    print("            This is enabled by default for PCL devices (mostly CRT instruments)")
    print("  -b <hex>: Background color in HTML notation, RGB or RGBA. Default: 000000 (black)")
    print("  -f <hex>: Foreground color in HTML notation, RGB or RGBA. Default: 22FF22 (CRT-green) or")
    print("            FFB811 (CRT-orange) depending on the instrument.")
    print("Misc:")
    print("  -g      : Debug mode. Prints details on terminal, and for PCL devices also saves the raw")
    print("            PCL buffer in 'buffer_debug.pcl'")
    print("  -C      : Shows a list of compatible devices")
    print("  -P <str>: Load this pcl file and process it. No instrument needs to be connected.")
    print("            Most other options will be ignored. An output buffer_debug.pgm file will be")
    print("            generated, which can contain mono or color data. From that a processed image")
    print("            buffer_debug.png is generated. Used for dev/debug only.")
    print("  -v      : Return version information")
    print("  -h      : Show this help message")
    print("")
    print("Version " + VERSION)
    print("")


# Natural sorting algo thanks to https://stackoverflow.com/questions/4836710
def _natural_sort(input_list):
    convert = lambda text: int(text) if text.isdigit() else text.lower()
    alphanum_key = lambda key: [convert(c) for c in re.split('([0-9]+)', key)]
    return sorted(input_list, key=alphanum_key)


def _print_device_list(dev_list):
    sorted_list = _natural_sort(dev_list)
    count = 0
    for device in sorted_list:
        print(str(device), end="")
        if device != sorted_list[-1]:
            print(",", end="")
        count = count + 1
        if count > 6:
            print("") # newline
            count = 0
        else:
            print(" ", end="")
    print("\n")


def _show_compatible_devices():

    hp_list = ( SYSTEM_PRINT_DEVICES + PRINTQ_DEVICES + PRINTQ_PCLCOLOR_DEVICES +
                PRINTQ_TIFF_DEVICES + PRINT_DEVICES + SAVDTIF_DEVICES +
                MMEM_STOR_SCR_DEVICES + HCOPY_DEVICES + OUTPPLOT_DEVICES)
    lecroy_list = ( LECROY_SCDP_DEVICES )

    print("\nCompatible with " + str(len(hp_list) + len(lecroy_list)) + " instruments:\n")
    print("Hewlett-Packard / Agilent / Keysight:\n")
    _print_device_list(hp_list)
    print("LeCroy:\n")
    _print_device_list(lecroy_list)
    print("Not every device is fully tested.")
    print("Please get in touch if you experience problems.")


def _process_debug_pcl_file(pcl_file, trim, margin, scale, recolor, foreground_color, background_color):

    buffer = _read_buffer_file(pcl_file)
    if buffer is None:
        sys.exit(1)
    output_buffer, width, height, color_mode = _extract_pcl_buffer(buffer)
    logging.debug("PCL buffer processed. Image size: %d x %d", width, height)
    _save_to_pgm("buffer_debug.pgm", width, height, color_mode, output_buffer) # .pgm file may be PPM/color inside
    logging.debug("Buffer saved to temporary PGM/PPM file")
    if _platform_dependent_settings() is False:
        sys.exit(1)

    # Format conversion
    logging.debug("Converting image format...")
    _execute_imagemagick([IMAGE_MAGICK_BINARY, "buffer_debug.pgm", "buffer_debug.png"])

    # ImageMagick beautification tricks
    _post_processing("buffer_debug.png", trim, margin, scale, recolor, foreground_color, background_color)
    logging.debug("Done with ImageMagick processing")


##############################################
#             Public functions
##############################################


def capture(instrument, filename, trim = None, margin = None, scale = False, recolor = False, foreground_color = None,
            background_color = None, invert_idn_order = False, manual_timeout = False):
    """Captures a screenshot from an instrument created with PyVISA"""

    if _platform_dependent_settings() is False:
        return False

    if background_color is None:
        background_color = "#000000"
    # (Foreground color is set later when model is known)
    if margin is None:
        margin = 4
    if trim is None:
        trim = False
    if filename is None:
        filename = ""

    model = _get_model(instrument, invert_idn_order)
    model == "8562A"	# mod by PA3AEF	
    if model is None:
        logging.error("Could not find the instrument model")
        return False

    # Foreground colors may depend on the instrument/CRT
    if foreground_color is None:
        if model in LECROY_SCDP_DEVICES: # Some devices are orange instead of green
            foreground_color = "#FFB811" # orange
        else:
            foreground_color = "#22FF22" # green

    instr.write("PRINT") # mod by PA3AEF
    buffer = _read_buffer(instrument, model, manual_timeout)
    if buffer is None:
        logging.error("Empty screenshot buffer")
        return False

    # gettempdir() returns a path with tilde abbreviation of long usernames
    # which we don't want when calling mogrify, so expand it
    tmpdir = os.path.realpath(tempfile.gettempdir())

    if ( model in SYSTEM_PRINT_DEVICES or
         model in PRINTQ_DEVICES or
         model in PRINTQ_PCLCOLOR_DEVICES or
         model in PRINT_DEVICES ): # PCL output instruments
        logging.debug("Using PCL buffer processing")

        tmp_filename = os.path.join(tmpdir, "capture_hpib.pbm")
        logging.debug("Temporary PGM file: %s", tmp_filename)

        # This can be used to explore a specific PCL buffer:
        # buffer = _read_buffer_file("my_sample_file.pcl")

        if DEBUG:
            logging.debug("Saving PCL buffer to buffer_debug.pcl...")
            with open('buffer_debug.pcl', 'wb') as file:
                file.write(buffer)

        # Extract bitmap from PCL and save to temporary file
        output_buffer, width, height, color_mode = _extract_pcl_buffer(buffer)
        logging.debug("PCL buffer processed. Image size: %d x %d", width, height)
        _save_to_pgm(tmp_filename, width, height, color_mode, output_buffer)
        logging.debug("Buffer saved to temporary PGM file")
        recolor = not color_mode

    elif model in OUTPPLOT_DEVICES: # HPGL output instruments
        logging.debug("Using HPGL buffer processing")
        hpgl_filename = os.path.join(tmpdir, "buffer.hpgl")
        with open(hpgl_filename, 'wb') as file:
            file.write(buffer)
        tmp_filename = "capture_hpib.tiff"
        if _convert_hpgl_to_tiff(hpgl_filename, tmp_filename) is False:
            return False
        if not DEBUG:
            os.remove(hpgl_filename)
        recolor = False

    else: # bitmap output instruments
        logging.debug("Using bitmap buffer processing")

        # Save to temporary file
        if model in MMEM_STOR_SCR_DEVICES: # these have GIF output
            tmp_filename = os.path.join(tmpdir, "capture_hpib.gif")
        else:
            tmp_filename = os.path.join(tmpdir, "capture_hpib.tiff") # includes LeCroy
        logging.debug("Temporary bitmap file: %s", tmp_filename)
        _save_to_bitmap(tmp_filename, buffer)
        logging.debug("Buffer saved to temporary bitmap image")
        recolor = False

    # Format conversion
    logging.debug("Converting image format...")
    _execute_imagemagick([IMAGE_MAGICK_BINARY, tmp_filename, filename])
    os.remove(tmp_filename)

    # ImageMagick beautification tricks
    _post_processing(filename, trim, margin, scale, recolor, foreground_color, background_color)
    logging.debug("Done with ImageMagick processing")

    return True


##############################################
#              Main program
##############################################


def _arg2int(argument):
    try:
        return int(argument)
    except ValueError:
        logging.error("'%s' is not a valid integer", argument)
        sys.exit()


def _main():

    global DEBUG

    # default parameters
    device_id = None
    device_bus = 0
    open_file_command = False
    background_color = None
    foreground_color = None
    output_filename = ""
    trim = False
    scale = False
    margin = 4
    backend = None
    swap_id_command_order = False
    identifier_string = None
    baud_rate = None
    recolor = False
    manual_timeout = False
    pcl_input_file = False

    logging.basicConfig(format='%(levelname)s:%(message)s', level=logging.WARNING) # levels: DEBUG, INFO, WARNING, ERROR

    try:
        opts, args = getopt.getopt(sys.argv[1:], "d:i:b:f:m:o:x:hcvgB:Is:p:r:CtT:P:") # args unused for the moment
    except getopt.GetoptError as err:
        logging.error(" %s. Try -h for help.", (err))
        sys.exit()

    for opt, val in opts:
        if opt == '-d':
            device_id = _arg2int(val)
        elif opt == '-i':
            device_bus = _arg2int(val)
        elif opt == '-b':
            if val[0] != '#':
                val = '#' + val
            background_color = val
        elif opt == '-f':
            if val[0] != '#':
                val = '#' + val
            foreground_color = val
        elif opt == '-o':
            output_filename = val
        elif opt == '-g':
            DEBUG = True
        elif opt == '-m':
            margin = _arg2int(val)
        elif opt == '-x':
            open_file_command = val
        elif opt == '-t':
            trim = True
        elif opt == '-c':
            recolor = True
        elif opt == '-p':
            scale = val
        elif opt == '-r':
            baud_rate = _arg2int(val)
        elif opt == '-B':
            backend = str(val)
        elif opt == '-I':
            swap_id_command_order = True
        elif opt == '-C':
            _show_compatible_devices()
            sys.exit()
        elif opt == '-h':
            _show_help()
            sys.exit()
        elif opt == '-s':
            identifier_string = str(val)
        elif opt == '-T':
            manual_timeout = _arg2int(val)
        elif opt == '-P':
            pcl_input_file = val
        elif opt == '-v':
            print("visashot.py", (VERSION))
            sys.exit()
        else:
            logging.warning("Ignored unrecognized option '%s'", (opt))

    if DEBUG is True:
        logging.getLogger().setLevel(logging.DEBUG) # levels: DEBUG, INFO, WARNING, ERROR

    if pcl_input_file:
        _process_debug_pcl_file(pcl_input_file, trim, margin, scale, recolor, foreground_color, background_color)
        sys.exit()

    if device_id is None and identifier_string is None:
        logging.error("No device specified: you must specify the device using -d or -s. Use -h for help.")
        sys.exit()

    if output_filename == "" and open_file_command is False:
        print("You must specify at least one of -x or -o output options. Use -h for help.")
        sys.exit()

    if output_filename == "":
        output_filename = os.path.join(tempfile.gettempdir(), "capture_hpib_tmp.png")
        logging.debug("Output filename: %s", output_filename)

    # Init our PyVISA system and get the instrument:
    try:
        if backend is None:
            logging.debug("Using default backend")
            resource_manager = pyvisa.ResourceManager()
        else:
            logging.debug("Using user-supplied backend '%s'", backend)
            resource_manager = pyvisa.ResourceManager('@' + backend)
    except Exception as exception:
        logging.error("Could not start pyvisa with backend \"%s\": %s", backend, str(exception))
        logging.error("Use pyvisa-info to get a list of available backends. Aborting.")
        sys.exit()

    logging.debug("PyVISA ressource manager started")
    try:
        if identifier_string is None:
            identifier_string = "GPIB" + str(device_bus) + "::" + str(device_id) + "::INSTR"
        instr = resource_manager.open_resource(identifier_string)
    except Exception as exception:
        logging.error("Could not access instrument %s using backend '%s': %s", identifier_string, backend, exception)
        sys.exit()

    if 'Serial' in instr.__str__() and baud_rate is not None:
        logging.debug("Setting baud rate to %d", baud_rate)
        instr.baud_rate = baud_rate

    logging.debug("PyVISA instrument initialized")

    # Get the screenshot
    rtn = capture(instr, output_filename, trim, margin, scale, recolor,
                  foreground_color, background_color, swap_id_command_order, manual_timeout)
    logging.debug("Capture completed, success = %s", str(rtn))

    # We're done talking to the instrument
    #if 'GPIB' in instr.__str__():
        # Set the instrument back to local
        #
        # instr.__str__() contains the instrument type set by PyVISA (GPIBInstrument, SerialInstrument...)
        # Our variable identifier_string also contains it but is user-supplied and could have more
        # variations than that PyVISA internal name.
        #
        # TODO: this is known to cause problems. Setting ren to zero (VI_GPIB_REN_DEASSERT can disable REN completely,
        #       for all devices, and even require a host reboot if the line cannot be reset (VI_GPIB_REN_ASSERT does not
        #       work on my machine with PyVISA). Some instruments can still be accessed after that (53310A) , but many
        #       will not (e.g. 34401A) and some will even stop sending valid *IDN? strings (3325B).
        #       We may need to use instrument-specific commands (e.g. SYS:LOCAL) but those are not commonly available.
        #       Finally, PYVISA does not recognize the VI_GPIB_REN_ASSERT_GTL and similar values, even though they are
        #       defined in the code. Only 0 (VI_GPIB_REN_DEASSERT) works.
        #instr.control_ren(0)

    # Close PyVISA
    resource_manager.close()

    if rtn is False:
        sys.exit()

    # Open in editing program if requested
    if open_file_command:
        logging.debug("Executing file open command")
        try:
            subprocess.Popen([open_file_command, output_filename])
            logging.debug("File command executed")
        except Exception as exception:
            logging.error("Could not open image with viewer '%s': %s", open_file_command, str(exception))


##############################################
#             Main execution
##############################################


if __name__ == "__main__":
    _main()
    logging.debug("Done")
