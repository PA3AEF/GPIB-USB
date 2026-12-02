import pyvisa
import time

COM_PORT = "ASRL9::INSTR"
GPIB_ADDR = 18

rm = pyvisa.ResourceManager("@py")
inst = rm.open_resource(COM_PORT)
inst.timeout = 20000
inst.write_termination = "\r"
inst.read_termination = "\n"
inst.write(f"++addr {GPIB_ADDR}")

def gpib_query(cmd, delay=0.2):
    inst.write(cmd)
    time.sleep(delay)
    inst.write("++read")
    return inst.read().strip()

# Test various commands
commands = ["ID?", "*IDN?", "FUNCGET?", "FUNC?", "STAT:FUNC?", "DATA?", "*OPC?"]

for cmd in commands:
    try:
        response = gpib_query(cmd)
        print(f"{cmd} -> {response}")
    except Exception as e:
        print(f"{cmd} -> ERROR: {e}")

inst.close()