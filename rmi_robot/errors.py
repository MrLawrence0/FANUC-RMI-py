"""RMI 错误码 → 错误信息映射表。

来源: B-84184EN/02 Appendix A — RMI ERRORID REFERENCE TABLE
"""

# ErrorID → (RMI Code, Error Message)
RMI_ERRORS: dict[int, tuple[str, str]] = {
    2556929: ("RMIT-001", "Internal System Error"),
    2556930: ("RMIT-002", "Invalid UTool Number"),
    2556931: ("RMIT-003", "Invalid UFrame Number"),
    2556932: ("RMIT-004", "Invalid Position Register"),
    2556933: ("RMIT-005", "Invalid Speed Override"),
    2556934: ("RMIT-006", "Cannot Execute TP program"),
    2556935: ("RMIT-007", "Controller Servo is Off"),
    2556936: ("RMIT-008", "Cannot Execute TP program"),
    2556937: ("RMIT-009", "RMI is Not Running"),
    2556938: ("RMIT-010", "TP Program is Not Paused"),
    2556939: ("RMIT-011", "Cannot Resume TP Program"),
    2556940: ("RMIT-012", "Cannot Reset Controller"),
    2556941: ("RMIT-013", "Invalid RMI Command"),
    2556942: ("RMIT-014", "RMI Command Fail"),
    2556943: ("RMIT-015", "Invalid Controller State"),
    2556944: ("RMIT-016", "Please Cycle Power"),
    2556945: ("RMIT-017", "Invalid Payload Schedule"),
    2556946: ("RMIT-018", "Invalid Motion Option"),
    2556947: ("RMIT-019", "Invalid Vision Register"),
    2556948: ("RMIT-020", "Invalid RMI Instruction"),
    2556949: ("RMIT-021", "Invalid Value"),
    2556950: ("RMIT-022", "Invalid Text String"),
    2556951: ("RMIT-023", "Invalid Position Data"),
    2556952: ("RMIT-024", "RMI is In HOLD State"),
    2556953: ("RMIT-025", "Remote Device Disconnected"),
    2556954: ("RMIT-026", "Robot is Already Connected"),
    2556955: ("RMIT-027", "Wait for Command Done"),
    2556956: ("RMIT-028", "Wait for Instruction Done"),
    2556957: ("RMIT-029", "Invalid sequence ID number"),
    2556958: ("RMIT-030", "Invalid Speed Type"),
    2556959: ("RMIT-031", "Invalid Speed Value"),
    2556960: ("RMIT-032", "Invalid Term Type"),
    2556961: ("RMIT-033", "Invalid Term Value"),
    2556962: ("RMIT-034", "Invalid LCB Port Type"),
    2556963: ("RMIT-035", "Invalid ACC Value"),
    2556964: ("RMIT-036", "Invalid Destination Position"),
    2556965: ("RMIT-037", "Invalid VIA Position"),
    2556966: ("RMIT-038", "Invalid Port Number"),
    2556967: ("RMIT-039", "Invalid Group Number"),
    2556968: ("RMIT-040", "Invalid Group Mask"),
    2556969: ("RMIT-041", "Joint motion with COORD"),
    2556970: ("RMIT-042", "Incremental motn with COORD"),
    2556971: ("RMIT-043", "Robot in Single Step Mode"),
    2556972: ("RMIT-044", "Invalid Position Data Type"),
    2556973: ("RMIT-045", "Ready for ASCII Packet"),
    2556974: ("RMIT-046", "ASCII Conversion Failed"),
    2556975: ("RMIT-047", "Invalid ASCII Instruction"),
    2556976: ("RMIT-048", "Invalid Number of Groups"),
    2556977: ("RMIT-049", "Invalid Instruction packet"),
    2556978: ("RMIT-050", "Invalid ASCII String packet"),
    2556979: ("RMIT-051", "Invalid ASCII string size"),
    2556980: ("RMIT-052", "Invalid Application Tool"),
    2556981: ("RMIT-053", "Invalid Call Program Name"),
}


def get_error_info(error_id: int) -> str:
    """根据 ErrorID 返回格式化错误信息。"""
    if error_id == 0:
        return "OK"
    info = RMI_ERRORS.get(error_id)
    if info:
        return f"{info[0]}: {info[1]}"
    return f"Unknown Error (ID={error_id})"


def get_error_name(error_id: int) -> str:
    """只返回错误名称, 如 'RMIT-050'。"""
    info = RMI_ERRORS.get(error_id)
    return info[0] if info else f"ERR-{error_id}"
