// Adapted from tehfalcon-vw/MIB2-Can-Bridge, MK5 power-safe sketch.
// Single-threaded per-session adapter. No device access or CAN forwarding.
#pragma once
#include <ctype.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
namespace legacy {
struct Frame {
  uint32_t id;
  uint8_t len;
  uint8_t buf[8];
};
class Session {
  using CAN_message_t = Frame;
  uint32_t now = 0, offset = 0;
  uint32_t millis() const { return now; }
  void delay(uint32_t ms) { offset += ms; }
  void writeVehicleFrame(uint32_t id, uint8_t len, const uint8_t *data) {
    if ((id != 0x680 && id != 0x682) || len > 8 || count >= 64) {
      overflow = true;
      return;
    }
    auto &out = pending[count++];
    out.frame = Frame{id, len, {}};
    memcpy(out.frame.buf, data, len);
    out.afterMs = offset;
  }
  void formatHexByte(uint8_t value, char *out) {
    static const char hex[] = "0123456789ABCDEF";
    out[0] = hex[(value >> 4) & 0x0F];
    out[1] = hex[value & 0x0F];
    out[2] = '\0';
  }

  static constexpr uint32_t DIMMING_CAN_ID = 0x635;
  static constexpr uint8_t DIMMING_FRAME_LEN = 3;
  static constexpr uint8_t DEFAULT_DAY_BRIGHTNESS = 0xFD;
  static constexpr uint8_t DEFAULT_LIGHTS_ON_MAX_BRIGHTNESS = 0xD0;
  static constexpr uint8_t DEFAULT_NIGHT_BRIGHTNESS = 0x20;

  static constexpr uint32_t DDP_AUDIO_TO_DISPLAY_ID = 0x680;
  static constexpr uint32_t DDP_AUDIO_FROM_DISPLAY_ID = 0x681;
  static constexpr uint32_t DDP_NAV_TO_DISPLAY_ID = 0x682;
  static constexpr uint32_t DDP_NAV_FROM_DISPLAY_ID = 0x683;
  static constexpr uint8_t DDP_AUDIO_DEVICE_ID = 0x52;
  static constexpr uint8_t DDP_NAV_DEVICE_ID = 0x4D;
  static constexpr uint8_t DDP_AUDIO_CENTRAL_AREA_ID = 0x00;
  static constexpr uint8_t DDP_NAV_CENTRAL_AREA_ID = 0x10;
  static constexpr uint32_t DDP_WAIT_TIMEOUT_MS = 1500;
  static constexpr uint32_t DDP_AREA_AVAILABLE_TIMEOUT_MS = 8000;
  static constexpr uint32_t DDP_KEEPALIVE_INTERVAL_MS = 1000;
  static constexpr uint32_t DDP_PERIODIC_REBIND_INTERVAL_MS = 30000;
  static constexpr uint32_t DDP_COLD_START_WINDOW_MS = 60000;
  static constexpr uint32_t DDP_COLD_START_DRAW_DELAY_MS = 5000;
  static constexpr uint32_t DDP_SESSION_STUCK_TIMEOUT_MS = 60000;
  static constexpr uint32_t DDP_NAV_GRAPHIC_SETTLE_MS = 120;
  // DBC: PQ35 infotainment CAN names 0x66C as BAP_AUDIO from Radio_2DIN.
  static constexpr uint32_t BAP_AUDIO_CAN_ID = 0x66C;
  // DBC: BAP_NAVI is the navigation/compass-module BAP channel.
  static constexpr uint32_t BAP_NAVI_CAN_ID = 0x67D;
  static constexpr uint32_t STEERING_BUTTON_CAN_ID = 0x5C1;
  static constexpr uint8_t BAP_RX_CHANNELS = 4;
  static constexpr uint8_t BAP_PAYLOAD_MAX = 240;
  static constexpr uint8_t AUDIO_LINE_MAX = 17;
  static constexpr uint8_t STEERING_BUTTON_CLEAR = 0x00;
  static constexpr uint8_t STEERING_BUTTON_MFD_UP = 0x22;
  static constexpr uint8_t STEERING_BUTTON_MFD_DOWN = 0x23;
  static constexpr uint8_t STEERING_BUTTON_RADIO_NEXT = 0x02;
  static constexpr uint8_t STEERING_BUTTON_RADIO_PREV = 0x03;
  static constexpr bool DEFAULT_AUDIO_TRANSLATE_ENABLED = true;
  static constexpr bool DEFAULT_NAV_TRANSLATE_ENABLED = true;
  static constexpr bool DEFAULT_NAV_ARROW_HINTS_ENABLED = true;
  static constexpr bool DEFAULT_STEERING_AUDIO_BUTTONS_ENABLED = true;
  static constexpr bool DEFAULT_DIMMER_MIRROR_ENABLED = false;
  static constexpr bool DEFAULT_DIMMER_SCALE_ENABLED = true;
  static constexpr uint8_t DIMMER_WHEEL_MIN_OBSERVED = 0x1A;
  static constexpr uint8_t DIMMER_WHEEL_MAX_OBSERVED = 0x64;

  // Tunable defaults. These are runtime-adjustable over USB serial.
  uint8_t dayBrightness = DEFAULT_DAY_BRIGHTNESS;
  uint8_t lightsOnMaxBrightness = DEFAULT_LIGHTS_ON_MAX_BRIGHTNESS;
  uint8_t nightBrightness = DEFAULT_NIGHT_BRIGHTNESS;

  // Observed Mk5/RCD330 behavior:
  // - 0x635 [3] 00 00 00 appears when lights are off, but MIB2/RCD330 treats
  // byte 2 as min brightness.
  // - 0x635 [3] NN 00 00 appears when lights are on, where NN follows the dash
  // dimmer. The reference RCD330 behavior leaves nonzero dimmer frames
  // unchanged so the radio can follow byte 0. Mirror and scale modes are
  // runtime fallbacks if a specific MIB2/RCD330 unit needs byte 2 populated.
  static constexpr uint8_t BRIGHTNESS_BYTE_INDEX = 2;
  enum class DdpState : uint8_t {
    Disabled,
    SendConnect,
    WaitConnect,
    SendIdentify,
    WaitIdentifyAck,
    WaitDisplayParams,
    SendAreaRequest,
    WaitAreaRequestAck,
    WaitAreaParams,
    SendBindAudio,
    WaitBindAck,
    WaitBindResponse,
    SendShowArea,
    WaitShowAck,
    WaitAreaAvailable,
    SendDrawTest,
    WaitDrawAck,
    WaitNavGraphicDelay,
    SendNavGraphic,
    WaitNavGraphicAck,
    Ready,
    Error
  };

  enum class DdpTarget : uint8_t { Audio, Navigation };
  uint8_t channelMode = 0; // 0=SingleAuto, 1=AudioOnly, 2=NavOnly

  bool ddpEnabled = false;
  DdpTarget ddpTarget = DdpTarget::Audio;
  DdpTarget ddpRenderedTarget = DdpTarget::Audio;
  DdpState ddpState = DdpState::Disabled;
  uint32_t ddpStateStartedMs = 0;
  uint32_t ddpLastKeepaliveMs = 0;
  uint8_t ddpTxSeq = 0;
  uint8_t ddpExpectedAck = 0;
  uint8_t ddpRxPayload[80];
  uint8_t ddpRxPayloadLen = 0;
  uint32_t ddpTxFrames = 0;
  uint32_t ddpRxFrames = 0;
  uint32_t ddpAcksSent = 0;
  uint32_t ddpAcksReceived = 0;
  uint32_t ddpDrawsCompleted = 0;
  bool ddpRedrawPending = false;
  bool ddpForceRedrawPending = false;
  uint8_t ddpNextFragment = 0;
  uint32_t coldStartMs = 0;
  bool pageHidden = false;
  uint32_t ddpSessionStartedMs = 0;
  uint32_t ddpEarliestDrawMs = 0;
  uint32_t ddpNextPeriodicRebindMs = 0;
  bool ddpRenderedPageValid = false;
  struct BapRxChannel {
    bool active;
    uint32_t canId;
    uint16_t len;
    uint16_t done;
    uint8_t opcode;
    uint8_t node;
    uint8_t port;
    uint8_t data[BAP_PAYLOAD_MAX];
  };

  struct BapDecodedFrame {
    uint32_t canId;
    bool multiframe;
    uint8_t opcode;
    uint8_t node;
    uint8_t port;
    uint16_t len;
    uint8_t data[BAP_PAYLOAD_MAX];
  };

  struct NavManeuverDescriptor {
    bool valid;
    uint8_t mainElement;
    uint8_t direction;
    uint8_t zLevel;
    uint8_t sidestreetLen;
  };

  enum class NavArrowShape : uint8_t {
    None,
    Straight,
    Left,
    Right,
    UTurnLeft,
    UTurnRight
  };

  BapRxChannel bapChannels[2][BAP_RX_CHANNELS]{};
  bool audioTranslateEnabled = DEFAULT_AUDIO_TRANSLATE_ENABLED;
  bool navTranslateEnabled = DEFAULT_NAV_TRANSLATE_ENABLED;
  bool navArrowHintsEnabled = DEFAULT_NAV_ARROW_HINTS_ENABLED;
  bool steeringAudioButtonsEnabled = DEFAULT_STEERING_AUDIO_BUTTONS_ENABLED;
  bool dimmerMirrorEnabled = DEFAULT_DIMMER_MIRROR_ENABLED;
  bool dimmerScaleEnabled = DEFAULT_DIMMER_SCALE_ENABLED;
  bool steeringTranslatedActive = false;
  bool navShowManeuverCodes = false;
  bool navRouteActive = false;

  uint32_t audioTextUpdates = 0;
  uint32_t navTextUpdates = 0;

  uint32_t steeringNextTranslations = 0;
  uint32_t steeringPrevTranslations = 0;
  char audioLine1[AUDIO_LINE_MAX] = "AUDIO";
  char audioLine2[AUDIO_LINE_MAX] = "Waiting radio";
  char lastFrequencyText[AUDIO_LINE_MAX] = "";
  char navLine1[AUDIO_LINE_MAX] = "NAV";
  char navLine2[AUDIO_LINE_MAX] = "Waiting route";
  char navDistanceText[AUDIO_LINE_MAX] = "";
  char navManeuverText[AUDIO_LINE_MAX] = "";
  static constexpr uint8_t NAV_STREET_MAX = 33;
  char navCurrentStreetText[NAV_STREET_MAX] = "";
  char navNextStreetText[NAV_STREET_MAX] = "";
  uint8_t navManeuverMainElement = 0xFF;
  uint8_t navManeuverDirection = 0xFF;
  uint8_t navManeuverZLevel = 0xFF;
  uint32_t navManeuverUpdates = 0;
  const char *ddpStateName(DdpState state) {
    switch (state) {
    case DdpState::Disabled:
      return "Disabled";
    case DdpState::SendConnect:
      return "SendConnect";
    case DdpState::WaitConnect:
      return "WaitConnect";
    case DdpState::SendIdentify:
      return "SendIdentify";
    case DdpState::WaitIdentifyAck:
      return "WaitIdentifyAck";
    case DdpState::WaitDisplayParams:
      return "WaitDisplayParams";
    case DdpState::SendAreaRequest:
      return "SendAreaRequest";
    case DdpState::WaitAreaRequestAck:
      return "WaitAreaRequestAck";
    case DdpState::WaitAreaParams:
      return "WaitAreaParams";
    case DdpState::SendBindAudio:
      return "SendBindAudio";
    case DdpState::WaitBindAck:
      return "WaitBindAck";
    case DdpState::WaitBindResponse:
      return "WaitBindResponse";
    case DdpState::SendShowArea:
      return "SendShowArea";
    case DdpState::WaitShowAck:
      return "WaitShowAck";
    case DdpState::WaitAreaAvailable:
      return "WaitAreaAvailable";
    case DdpState::SendDrawTest:
      return "SendDrawTest";
    case DdpState::WaitDrawAck:
      return "WaitDrawAck";
    case DdpState::WaitNavGraphicDelay:
      return "WaitNavGraphicDelay";
    case DdpState::SendNavGraphic:
      return "SendNavGraphic";
    case DdpState::WaitNavGraphicAck:
      return "WaitNavGraphicAck";
    case DdpState::Ready:
      return "Ready";
    case DdpState::Error:
      return "Error";
    }
    return "Unknown";
  }

  const char *ddpTargetName(DdpTarget target) {
    switch (target) {
    case DdpTarget::Audio:
      return "Audio";
    case DdpTarget::Navigation:
      return "Navigation";
    }
    return "Unknown";
  }

  uint32_t ddpTxCanId() {
    switch (ddpTarget) {
    case DdpTarget::Audio:
      return DDP_AUDIO_TO_DISPLAY_ID;
    case DdpTarget::Navigation:
      return DDP_NAV_TO_DISPLAY_ID;
    }
    return DDP_AUDIO_TO_DISPLAY_ID;
  }

  uint32_t ddpRxCanId() {
    switch (ddpTarget) {
    case DdpTarget::Audio:
      return DDP_AUDIO_FROM_DISPLAY_ID;
    case DdpTarget::Navigation:
      return DDP_NAV_FROM_DISPLAY_ID;
    }
    return DDP_AUDIO_FROM_DISPLAY_ID;
  }

  uint8_t ddpDeviceId() {
    switch (ddpTarget) {
    case DdpTarget::Audio:
      return DDP_AUDIO_DEVICE_ID;
    case DdpTarget::Navigation:
      return DDP_NAV_DEVICE_ID;
    }
    return DDP_AUDIO_DEVICE_ID;
  }

  uint8_t ddpCentralAreaId() {
    switch (ddpTarget) {
    case DdpTarget::Audio:
      return DDP_AUDIO_CENTRAL_AREA_ID;
    case DdpTarget::Navigation:
      return DDP_NAV_CENTRAL_AREA_ID;
    }
    return DDP_AUDIO_CENTRAL_AREA_ID;
  }

  const char *ddpPageTitle() {
    switch (ddpTarget) {
    case DdpTarget::Audio:
      return "Audio";
    case DdpTarget::Navigation:
      return "Nav";
    }
    return "Audio";
  }

  void copyAudioLine(char *dest, const char *source) {
    uint8_t i = 0;
    while (source[i] != '\0' && i + 1 < AUDIO_LINE_MAX) {
      dest[i] = source[i];
      i++;
    }
    dest[i] = '\0';
  }

  bool isDefaultAudioWaitingText() {
    return strcmp(audioLine1, "AUDIO") == 0 &&
           strcmp(audioLine2, "Waiting radio") == 0;
  }

  bool audioPageActivelyShowing() {
    return ddpEnabled && ddpState == DdpState::Ready && ddpRenderedPageValid &&
           ddpTarget == DdpTarget::Audio &&
           ddpRenderedTarget == DdpTarget::Audio && !navRouteActive;
  }

  bool audioPeriodicRefreshAllowed() {
    return ddpEnabled && ddpState == DdpState::Ready &&
           ddpTarget == DdpTarget::Audio && !navRouteActive;
  }

  bool navPageActivelyShowing() {
    return ddpEnabled && ddpState == DdpState::Ready && ddpRenderedPageValid &&
           ddpTarget == DdpTarget::Navigation &&
           ddpRenderedTarget == DdpTarget::Navigation && navRouteActive;
  }

  bool navPeriodicRefreshAllowed() {
    return ddpEnabled && ddpState == DdpState::Ready &&
           ddpTarget == DdpTarget::Navigation && navRouteActive;
  }

  bool isSteeringButtonFrame(const CAN_message_t &msg) {
    return msg.id == STEERING_BUTTON_CAN_ID && (msg.len == 4 || msg.len == 8);
  }

  bool rewriteSteeringButtonsForAudioPage(CAN_message_t &msg) {
    if (!steeringAudioButtonsEnabled || !isSteeringButtonFrame(msg)) {
      return false;
    }

    const uint8_t originalButton = msg.buf[0];
    if (originalButton == STEERING_BUTTON_CLEAR && steeringTranslatedActive) {
      steeringTranslatedActive = false;

      return true;
    }

    if (!audioPageActivelyShowing() && !navPageActivelyShowing()) {
      return false;
    }

    if (originalButton == STEERING_BUTTON_MFD_UP) {
      msg.buf[0] = STEERING_BUTTON_RADIO_NEXT;
      steeringTranslatedActive = true;
      steeringNextTranslations++;

      return true;
    }

    if (originalButton == STEERING_BUTTON_MFD_DOWN) {
      msg.buf[0] = STEERING_BUTTON_RADIO_PREV;
      steeringTranslatedActive = true;
      steeringPrevTranslations++;

      return true;
    }

    return false;
  }

  void requestDdpRedraw() { ddpRedrawPending = true; }

  void requestDdpForceRedraw() {
    ddpRedrawPending = true;
    ddpForceRedrawPending = true;
  }

  void ddpSetState(DdpState state) {
    ddpState = state;
    ddpStateStartedMs = millis();
  }

  bool deadlineReached(uint32_t now, uint32_t deadline) {
    return deadline != 0 && static_cast<int32_t>(now - deadline) >= 0;
  }
  void completeDdpDraw(const char *) {
    if (ddpState == DdpState::WaitDrawAck &&
        ddpTarget == DdpTarget::Navigation &&
        currentNavArrowShape() != NavArrowShape::None) {

      ddpSetState(DdpState::WaitNavGraphicDelay);
      return;
    }

    if (ddpState != DdpState::WaitDrawAck &&
        ddpState != DdpState::WaitNavGraphicAck) {
      return;
    }

    ddpDrawsCompleted++;
    ddpRenderedTarget = ddpTarget;
    ddpRenderedPageValid = true;
    ddpNextPeriodicRebindMs = millis() + DDP_PERIODIC_REBIND_INTERVAL_MS;

    ddpSetState(DdpState::Ready);
  }

  bool ddpColdStartActive() {
    return millis() - coldStartMs < DDP_COLD_START_WINDOW_MS;
  }

  void suspendDdpForSleep() {
    ddpEnabled = false;
    ddpRedrawPending = false;
    ddpForceRedrawPending = false;
    ddpRxPayloadLen = 0;
    ddpNextPeriodicRebindMs = 0;
    ddpRenderedPageValid = false;
    ddpSetState(DdpState::Disabled);
  }

  void sendDdpControl(const uint8_t *data, uint8_t len) {
    writeVehicleFrame(ddpTxCanId(), len, data);
    ddpTxFrames++;
  }

  void sendDdpAck(uint8_t nextSequence) {
    uint8_t data[] = {static_cast<uint8_t>(0xB0 | (nextSequence & 0x0F))};
    sendDdpControl(data, sizeof(data));
    ddpAcksSent++;
  }

  void sendDdpConnectRequest() {
    const uint8_t data[] = {0xA0, 0x04, 0x59, 0xFF, 0x32, 0xFF};
    sendDdpControl(data, sizeof(data));
  }

  void sendDdpConnectionResponse() {
    const uint8_t data[] = {0xA1, 0x04, 0x59, 0xFF, 0x32, 0xFF};
    sendDdpControl(data, sizeof(data));
  }

  void sendDdpKeepalive() {
    const uint8_t data[] = {0xA3};
    sendDdpControl(data, sizeof(data));
    ddpLastKeepaliveMs = millis();
  }

  uint8_t sendTpPayload(const uint8_t *payload, uint8_t len) {
    uint8_t offset = 0;
    uint8_t lastExpectedAck = 0;

    while (offset < len) {
      const uint8_t remaining = len - offset;
      const uint8_t chunk = remaining > 7 ? 7 : remaining;
      const bool lastFrame = (offset + chunk) >= len;
      uint8_t frame[8] = {};

      // Use no-ack continuation frames and an ack-required final frame.
      frame[0] =
          static_cast<uint8_t>((lastFrame ? 0x10 : 0x20) | (ddpTxSeq & 0x0F));
      for (uint8_t i = 0; i < chunk; ++i) {
        frame[i + 1] = payload[offset + i];
      }

      writeVehicleFrame(ddpTxCanId(), chunk + 1, frame);
      ddpTxFrames++;

      ddpTxSeq = (ddpTxSeq + 1) & 0x0F;
      offset += chunk;
      lastExpectedAck = static_cast<uint8_t>(0xB0 | (ddpTxSeq & 0x0F));
      delay(5);
    }

    ddpExpectedAck = lastExpectedAck;
    return ddpExpectedAck;
  }

  void sendDdpIdentifyRadio() {
    const uint8_t payload[] = {0x00, ddpDeviceId(), 0x00, 0xFF};
    sendTpPayload(payload, sizeof(payload));
  }

  void sendDdpCentralAreaRequest() {
    const uint8_t payload[] = {0x01, 0x12};
    sendTpPayload(payload, sizeof(payload));
  }

  void sendDdpBindAudioArea() {
    uint8_t payload[14] = {
        0x02, 0x70, ddpDeviceId(), 0x12, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0};
    const char *title = ddpPageTitle();
    uint8_t titleLen = 0;
    while (title[titleLen] != '\0' && titleLen < 10) {
      payload[4 + titleLen] = static_cast<uint8_t>(title[titleLen]);
      titleLen++;
    }
    sendTpPayload(payload, static_cast<uint8_t>(4 + titleLen));
  }

  void sendDdpShowCentralArea() {
    const uint8_t payload[] = {0x0C, ddpCentralAreaId()};
    sendTpPayload(payload, sizeof(payload));
  }

  uint8_t appendDdpClear(uint8_t *payload, uint8_t offset) {
    payload[offset++] = 0x60;
    payload[offset++] = 0x09;
    payload[offset++] = 0x00;
    payload[offset++] = 0x00;
    payload[offset++] = 0x00;
    payload[offset++] = 0x00;
    payload[offset++] = 0x00;
    payload[offset++] = 0x6E;
    payload[offset++] = 0x00;
    payload[offset++] = 0x5B;
    payload[offset++] = 0x00;
    return offset;
  }

  uint8_t appendDdpText(uint8_t *payload, uint8_t offset, uint8_t x, uint8_t y,
                        const char *text) {
    uint8_t textLen = 0;
    while (text[textLen] != '\0' && textLen < 16) {
      textLen++;
    }

    payload[offset++] = 0x61;
    payload[offset++] = 0x00;
    payload[offset++] = 0x00;
    payload[offset++] = 0x00;
    payload[offset++] = x;
    payload[offset++] = 0x00;
    payload[offset++] = y;
    payload[offset++] = 0x00;

    payload[offset - 7] = static_cast<uint8_t>(6 + textLen);

    for (uint8_t i = 0; i < textLen && offset < BAP_PAYLOAD_MAX; ++i) {
      payload[offset++] = static_cast<uint8_t>(text[i]);
    }
    return offset;
  }

  uint8_t appendDdpRectangle(uint8_t *payload, uint8_t offset, uint8_t x,
                             uint8_t y, uint8_t width, uint8_t height) {
    if (offset + 11 > BAP_PAYLOAD_MAX) {
      return offset;
    }

    payload[offset++] = 0x60;
    payload[offset++] = 0x09;
    payload[offset++] = 0x02;
    payload[offset++] = x;
    payload[offset++] = 0x00;
    payload[offset++] = y;
    payload[offset++] = 0x00;
    payload[offset++] = width;
    payload[offset++] = 0x00;
    payload[offset++] = height;
    payload[offset++] = 0x00;
    return offset;
  }

  NavArrowShape currentNavArrowShape() {
    if (!navArrowHintsEnabled || navManeuverMainElement == 0xFF ||
        navManeuverDirection == 0xFF) {
      return NavArrowShape::None;
    }

    switch (navManeuverMainElement) {
    case 0x00: // No symbol
    case 0x01: // No information
    case 0x03: // Arrived
    case 0x04: // Near destination
    case 0x05: // Arrived off-map
      return NavArrowShape::None;
    case 0x0F: // Exit right
    case 0x11: // Roundabout side road right
    case 0x15: // Roundabout, right-hand traffic
      return NavArrowShape::Right;
    case 0x10: // Exit left
    case 0x12: // Roundabout side road left
    case 0x16: // Roundabout, left-hand traffic
      return NavArrowShape::Left;
    case 0x19:
      return navManeuverDirection > 0x80 ? NavArrowShape::UTurnRight
                                         : NavArrowShape::UTurnLeft;
    default:
      break;
    }

    if (navManeuverDirection == 0x00) {
      return NavArrowShape::Straight;
    }
    if (navManeuverDirection < 0x80) {
      return NavArrowShape::Left;
    }
    if (navManeuverDirection > 0x80) {
      return NavArrowShape::Right;
    }
    return NavArrowShape::UTurnLeft;
  }

  void sendDdpNavGraphic() {
    uint8_t payload[BAP_PAYLOAD_MAX] = {};
    uint8_t offset = 0;
    payload[offset++] = 0x09;
    payload[offset++] = ddpCentralAreaId();

    switch (currentNavArrowShape()) {
    case NavArrowShape::Straight:
      offset = appendDdpRectangle(payload, offset, 17, 10, 7, 4);
      offset = appendDdpRectangle(payload, offset, 13, 14, 15, 4);
      offset = appendDdpRectangle(payload, offset, 18, 18, 5, 28);
      break;
    case NavArrowShape::Left:
      offset = appendDdpRectangle(payload, offset, 28, 22, 5, 24);
      offset = appendDdpRectangle(payload, offset, 10, 22, 23, 5);
      offset = appendDdpRectangle(payload, offset, 6, 18, 8, 4);
      offset = appendDdpRectangle(payload, offset, 3, 22, 11, 5);
      offset = appendDdpRectangle(payload, offset, 6, 27, 8, 4);
      break;
    case NavArrowShape::Right:
      offset = appendDdpRectangle(payload, offset, 10, 22, 5, 24);
      offset = appendDdpRectangle(payload, offset, 10, 22, 23, 5);
      offset = appendDdpRectangle(payload, offset, 29, 18, 8, 4);
      offset = appendDdpRectangle(payload, offset, 29, 22, 11, 5);
      offset = appendDdpRectangle(payload, offset, 29, 27, 8, 4);
      break;
    case NavArrowShape::UTurnLeft:
      offset = appendDdpRectangle(payload, offset, 28, 15, 5, 31);
      offset = appendDdpRectangle(payload, offset, 12, 15, 21, 5);
      offset = appendDdpRectangle(payload, offset, 12, 15, 5, 13);
      offset = appendDdpRectangle(payload, offset, 8, 24, 13, 5);
      offset = appendDdpRectangle(payload, offset, 11, 29, 7, 4);
      break;
    case NavArrowShape::UTurnRight:
      offset = appendDdpRectangle(payload, offset, 10, 15, 5, 31);
      offset = appendDdpRectangle(payload, offset, 10, 15, 21, 5);
      offset = appendDdpRectangle(payload, offset, 26, 15, 5, 13);
      offset = appendDdpRectangle(payload, offset, 22, 24, 13, 5);
      offset = appendDdpRectangle(payload, offset, 25, 29, 7, 4);
      break;
    case NavArrowShape::None:
      break;
    }

    payload[offset++] = 0x08;
    sendTpPayload(payload, offset);
  }

  void sendDdpDraw() {
    uint8_t payload[BAP_PAYLOAD_MAX] = {};
    uint8_t offset = 0;
    payload[offset++] = 0x09;
    payload[offset++] = ddpCentralAreaId();
    offset = appendDdpClear(payload, offset);

    switch (ddpTarget) {
    case DdpTarget::Navigation:
      if (currentNavArrowShape() != NavArrowShape::None) {
        offset =
            appendDdpText(payload, offset, 0x30, 0x18, navDistanceText);
        offset = appendDdpText(payload, offset, 0x03, 0x34, navLine2);
      } else {
        offset = appendDdpText(payload, offset, 0x03, 0x18, navLine1);
        offset = appendDdpText(payload, offset, 0x03, 0x34, navLine2);
      }
      break;
    case DdpTarget::Audio:
    default:
      offset = appendDdpText(payload, offset, 0x03, 0x18, audioLine1);
      offset = appendDdpText(payload, offset, 0x03, 0x34, audioLine2);
      break;
    }
    payload[offset++] = 0x08;

    sendTpPayload(payload, offset);
  }

  void ddpResetCounters() {
    ddpTxFrames = 0;
    ddpRxFrames = 0;
    ddpAcksSent = 0;
    ddpAcksReceived = 0;
    ddpDrawsCompleted = 0;
  }

  void ddpStart() {
    pageHidden = false;
    ddpEnabled = true;
    ddpRedrawPending = false;
    ddpForceRedrawPending = false;
    ddpTxSeq = 0;
    ddpExpectedAck = 0;
    ddpRxPayloadLen = 0;
    ddpLastKeepaliveMs = 0;
    ddpSessionStartedMs = millis();
    ddpEarliestDrawMs = 0;
    ddpNextPeriodicRebindMs = 0;
    ddpRenderedPageValid = false;
    ddpResetCounters();
    ddpSetState(DdpState::SendConnect);
  }

  void selectDdpTarget(DdpTarget target) {
    if (ddpTarget == target)
      return;

    if (ddpEnabled && ddpState != DdpState::SendConnect) {
      const uint8_t close[] = {0xa8};
      sendDdpControl(close, 1);
    }
    ddpTarget = target;
    if (ddpEnabled) {
      ddpStart();
    }
  }

  void applyAutomaticDdpPriority() {
    if (!ddpEnabled) {
      return;
    }
    if (channelMode == 1) {
      selectDdpTarget(DdpTarget::Audio);
      return;
    }
    if (channelMode == 2) {
      selectDdpTarget(DdpTarget::Navigation);
      return;
    }

    const DdpTarget desiredTarget =
        navRouteActive ? DdpTarget::Navigation : DdpTarget::Audio;
    selectDdpTarget(desiredTarget);
  }

  void ddpStop() {
    ddpEnabled = false;
    ddpRedrawPending = false;
    ddpForceRedrawPending = false;
    ddpRxPayloadLen = 0;
    ddpNextPeriodicRebindMs = 0;
    ddpRenderedPageValid = false;
    ddpSetState(DdpState::Disabled);
  }

  void processDdpPayload(const uint8_t *payload, uint8_t len) {
    if (len == 0) {
      return;
    }

    const uint8_t command = payload[0];

    if ((ddpState == DdpState::WaitDisplayParams ||
         ddpState == DdpState::WaitAreaParams) && (command == 0x23 || command == 0x27))
      return; // Unsolicited page status is not a parameter response.

    if (ddpState == DdpState::WaitDisplayParams) {
      ddpSetState(DdpState::SendAreaRequest);
      return;
    }

    if (ddpState == DdpState::WaitAreaParams) {
      ddpSetState(DdpState::SendBindAudio);
      return;
    }

    if (command == 0x23 && len >= 4) {
      const uint8_t areaId = payload[1];
      const bool areaAvailable = payload[2] == 0x01;

      if (areaId != ddpCentralAreaId() || payload[2] > 1)
        return;
      if (!areaAvailable) {
        if (ddpRenderedPageValid || ddpState == DdpState::WaitDrawAck ||
            ddpState == DdpState::WaitNavGraphicAck ||
            ddpState == DdpState::WaitNavGraphicDelay ||
            ddpState == DdpState::SendNavGraphic || ddpState == DdpState::SendDrawTest) {
          ddpRenderedPageValid = false;
          pageHidden = true;
          ddpSetState(DdpState::WaitAreaAvailable);
        }
        return;
      }
      if (ddpState == DdpState::WaitBindResponse) {
        ddpSetState(DdpState::SendShowArea);
        return;
      }

      if (ddpState == DdpState::WaitAreaAvailable &&
          areaId == ddpCentralAreaId()) {
        if (areaAvailable) {
          ddpSessionStartedMs = millis();
          ddpEarliestDrawMs = !pageHidden && ddpColdStartActive()
                                  ? millis() + DDP_COLD_START_DRAW_DELAY_MS
                                  : 0;
          pageHidden = false;
          ddpSetState(DdpState::SendDrawTest);
        }
        return;
      }

      if (ddpState == DdpState::WaitDrawAck && areaId == ddpCentralAreaId()) {
        completeDdpDraw(areaAvailable ? "area-available status"
                                      : "area-status response");
        return;
      }
    }

    if ((ddpState == DdpState::WaitDrawAck || ddpState == DdpState::WaitNavGraphicAck) && command == 0x27 && len >= 3 &&
        payload[1] == ddpCentralAreaId()) {
      completeDdpDraw("render-complete payload");
    }
  }

  bool handleDdpVehicleFrame(const CAN_message_t &msg) {
    if (!ddpEnabled || msg.id != ddpRxCanId()) {
      return false;
    }

    ddpRxFrames++;

    if (msg.len == 0) {
      return true;
    }

    const uint8_t control = msg.buf[0];
    const uint8_t highNibble = control & 0xF0;
    const uint8_t sequence = control & 0x0F;

    if (control == 0xA1) {
      if (ddpState == DdpState::WaitConnect) {
        ddpSetState(DdpState::SendIdentify);
      }
      return true;
    }

    if (control == 0xA3) {
      sendDdpConnectionResponse();
      return true;
    }

    if (control == 0xA8) {
      if (ddpRenderedPageValid || pageHidden)
        ddpSessionStartedMs = millis();
      ddpRenderedPageValid = pageHidden = false;
      ddpRxPayloadLen = 0;
      ddpSetState(DdpState::Error);
      return true;
    }

    if (highNibble == 0xB0) {
      ddpAcksReceived++;
      if (control != ddpExpectedAck)
        return true;

      switch (ddpState) {
      case DdpState::WaitIdentifyAck:
        ddpSetState(DdpState::WaitDisplayParams);
        break;
      case DdpState::WaitAreaRequestAck:
        ddpSetState(DdpState::WaitAreaParams);
        break;
      case DdpState::WaitBindAck:
        ddpSetState(DdpState::WaitBindResponse);
        break;
      case DdpState::WaitShowAck:
        // The cluster can ACK the show command before the central area is
        // ready. Wait for the follow-up area-available status so the first draw
        // is not accepted by transport but dropped by the MFD.
        ddpSetState(DdpState::WaitAreaAvailable);
        break;
      case DdpState::WaitDrawAck:
        // The render-complete payload often follows, but some clusters only ACK
        // the transfer. Treat the ACK as enough to avoid getting stuck during
        // rapid audio/RDS redraws.
        completeDdpDraw("transport ack");
        break;
      case DdpState::WaitNavGraphicAck:
        if (control == ddpExpectedAck) {
          completeDdpDraw("nav graphic transport ack");
        }
        break;
      default:
        break;
      }
      return true;
    }

    // Backpressure is not a render confirmation. Keep the bounded ACK timeout.
    if (highNibble == 0x90)
      return true;

    if (highNibble == 0x00 || highNibble == 0x10 || highNibble == 0x20 ||
        highNibble == 0x30) {
      const bool ackRequired = highNibble == 0x00 || highNibble == 0x10;
      const bool lastFrame = highNibble == 0x10 || highNibble == 0x30;

      if (msg.len < 2 || (ddpRxPayloadLen && sequence != ddpNextFragment) ||
          ddpRxPayloadLen + msg.len - 1u > sizeof(ddpRxPayload)) {
        ddpRxPayloadLen = 0;
        if (pageHidden || ddpRenderedPageValid)
          ddpSessionStartedMs = millis();
        pageHidden = ddpRenderedPageValid = false;
        ddpSetState(DdpState::SendConnect);
        return true;
      }
      ddpNextFragment = (sequence + 1) & 15;
      for (uint8_t i = 1; i < msg.len; ++i)
        ddpRxPayload[ddpRxPayloadLen++] = msg.buf[i];

      if (ackRequired) {
        sendDdpAck((sequence + 1) & 0x0F);
      }

      if (lastFrame) {
        processDdpPayload(ddpRxPayload, ddpRxPayloadLen);
        ddpRxPayloadLen = 0;
      }
      return true;
    }

    return true;
  }

  void ddpTick() {
    const uint32_t now = millis();

    if (channelMode == 2) {
      if (navRouteActive && !ddpEnabled) {
        ddpTarget = DdpTarget::Navigation;
        ddpStart();
      } else if (!navRouteActive && ddpEnabled) {
        if (ddpState != DdpState::SendConnect) {
          const uint8_t close[] = {0xa8};
          sendDdpControl(close, 1);
        }
        ddpStop();
        return;
      }
    }

    if (!ddpEnabled) {
      return;
    }

    if (pageHidden) {
      if (now - ddpLastKeepaliveMs >= DDP_KEEPALIVE_INTERVAL_MS)
        sendDdpKeepalive();
      return;
    }
    if (!ddpRenderedPageValid &&
        now - ddpSessionStartedMs > DDP_SESSION_STUCK_TIMEOUT_MS) {

      suspendDdpForSleep();
      return;
    }

    applyAutomaticDdpPriority();

    if (ddpState != DdpState::Ready && ddpState != DdpState::SendConnect &&
        ddpState != DdpState::SendIdentify &&
        ddpState != DdpState::SendAreaRequest &&
        ddpState != DdpState::SendBindAudio &&
        ddpState != DdpState::SendShowArea &&
        ddpState != DdpState::SendDrawTest &&
        ddpState != DdpState::SendNavGraphic &&
        now - ddpStateStartedMs > (ddpState == DdpState::WaitAreaAvailable
                                       ? DDP_AREA_AVAILABLE_TIMEOUT_MS
                                       : DDP_WAIT_TIMEOUT_MS)) {

      ddpSetState(DdpState::SendConnect);
    }

    switch (ddpState) {
    case DdpState::SendConnect:
      if (ddpRenderedPageValid)
        ddpSessionStartedMs = now;
      ddpRenderedPageValid = pageHidden = false;
      ddpRxPayloadLen = 0;
      ddpTxSeq = 0;
      sendDdpConnectRequest();
      ddpSetState(DdpState::WaitConnect);
      break;
    case DdpState::SendIdentify:
      sendDdpIdentifyRadio();
      ddpSetState(DdpState::WaitIdentifyAck);
      break;
    case DdpState::SendAreaRequest:
      sendDdpCentralAreaRequest();
      ddpSetState(DdpState::WaitAreaRequestAck);
      break;
    case DdpState::SendBindAudio:
      sendDdpBindAudioArea();
      ddpSetState(DdpState::WaitBindAck);
      break;
    case DdpState::SendShowArea:
      sendDdpShowCentralArea();
      ddpSetState(DdpState::WaitShowAck);
      break;
    case DdpState::SendDrawTest:
      if (ddpEarliestDrawMs != 0 && !deadlineReached(now, ddpEarliestDrawMs)) {
        if (now - ddpLastKeepaliveMs >= DDP_KEEPALIVE_INTERVAL_MS)
          sendDdpKeepalive();
        break;
      }
      ddpEarliestDrawMs = 0;
      ddpRedrawPending = false;
      ddpForceRedrawPending = false;
      sendDdpDraw();
      ddpSetState(DdpState::WaitDrawAck);
      break;
    case DdpState::WaitNavGraphicDelay:
      if (now - ddpStateStartedMs >= DDP_NAV_GRAPHIC_SETTLE_MS) {
        ddpSetState(DdpState::SendNavGraphic);
      }
      break;
    case DdpState::SendNavGraphic:
      sendDdpNavGraphic();
      ddpSetState(DdpState::WaitNavGraphicAck);
      break;
    case DdpState::Ready:
      if (deadlineReached(now, ddpNextPeriodicRebindMs)) {
        ddpNextPeriodicRebindMs = 0;
        if (audioPeriodicRefreshAllowed() || navPeriodicRefreshAllowed()) {

          ddpSetState(DdpState::SendShowArea);
          break;
        }
      }
      if (ddpRedrawPending) {
        if (!ddpForceRedrawPending && ddpTarget == DdpTarget::Audio &&
            !audioPageActivelyShowing()) {
          ddpRedrawPending = false;
          break;
        }
        if (!ddpForceRedrawPending && ddpTarget == DdpTarget::Navigation &&
            !navPageActivelyShowing()) {
          ddpRedrawPending = false;
          break;
        }
        // A naked redraw from Ready can be ignored after ignition wake. Re-show
        // the area first so the cluster re-presents the page before drawing.
        ddpSetState(DdpState::SendShowArea);
        break;
      }
      if (now - ddpLastKeepaliveMs > DDP_KEEPALIVE_INTERVAL_MS) {
        sendDdpKeepalive();
      }
      break;
    case DdpState::Error:
      break;
    default:
      break;
    }
  }

  bool finishBapFrame(const BapRxChannel &channel, BapDecodedFrame &decoded) {
    if (channel.len > BAP_PAYLOAD_MAX) {
      return false;
    }

    decoded.canId = channel.canId;
    decoded.multiframe = true;
    decoded.opcode = channel.opcode;
    decoded.node = channel.node;
    decoded.port = channel.port;
    decoded.len = channel.len;
    for (uint16_t i = 0; i < channel.len; ++i) {
      decoded.data[i] = channel.data[i];
    }
    return true;
  }

  bool decodeBapFrame(const CAN_message_t &msg, BapDecodedFrame &decoded) {
    const uint8_t first = msg.buf[0];

    if ((first & 0x80) == 0) {
      const uint16_t header =
          (static_cast<uint16_t>(msg.buf[0]) << 8) | msg.buf[1];
      decoded.canId = msg.id;
      decoded.multiframe = false;
      decoded.opcode = (header >> 12) & 0x07;
      decoded.node = (header >> 6) & 0x3F;
      decoded.port = header & 0x3F;
      decoded.len = msg.len - 2;
      for (uint16_t i = 0; i < decoded.len && i < BAP_PAYLOAD_MAX; ++i) {
        decoded.data[i] = msg.buf[i + 2];
      }
      return decoded.len <= BAP_PAYLOAD_MAX;
    }

    const uint8_t channelIndex = (first >> 4) & 0x03;
    BapRxChannel &channel =
        bapChannels[msg.id == BAP_NAVI_CAN_ID][channelIndex];

    if ((first & 0x40) == 0) {
      if (msg.len < 4) {
        channel.active = false;
        return false;
      }

      const uint16_t totalLen =
          (static_cast<uint16_t>(first & 0x0F) << 8) | msg.buf[1];
      const uint16_t header =
          (static_cast<uint16_t>(msg.buf[2]) << 8) | msg.buf[3];
      const uint8_t thisLen = msg.len - 4;

      channel.active = totalLen <= BAP_PAYLOAD_MAX;
      channel.canId = msg.id;
      channel.len = totalLen;
      channel.done = 0;
      channel.opcode = (header >> 12) & 0x07;
      channel.node = (header >> 6) & 0x3F;
      channel.port = header & 0x3F;

      if (!channel.active || thisLen > channel.len) {
        channel.active = false;
        return false;
      }

      for (uint8_t i = 0; i < thisLen; ++i) {
        channel.data[channel.done++] = msg.buf[i + 4];
      }

      if (channel.done == channel.len) {
        const bool ok = finishBapFrame(channel, decoded);
        channel.active = false;
        return ok;
      }
      return false;
    }

    if (!channel.active || channel.canId != msg.id) {
      return false;
    }

    const uint8_t thisLen = msg.len - 1;
    if (channel.done + thisLen > channel.len) {
      channel.active = false;
      return false;
    }

    for (uint8_t i = 0; i < thisLen; ++i) {
      channel.data[channel.done++] = msg.buf[i + 1];
    }

    if (channel.done == channel.len) {
      const bool ok = finishBapFrame(channel, decoded);
      channel.active = false;
      return ok;
    }

    return false;
  }

  bool extractPrintableBapText(const BapDecodedFrame &frame, char *out,
                               uint8_t outSize) {
    uint16_t bestStart = 0;
    uint8_t bestLen = 0;
    uint16_t runStart = 0;
    uint8_t runLen = 0;

    for (uint16_t i = 0; i < frame.len && i < BAP_PAYLOAD_MAX; ++i) {
      const uint8_t c = frame.data[i];
      const bool printable = c >= 0x20 && c <= 0x7E;

      if (printable) {
        if (runLen == 0) {
          runStart = i;
        }
        runLen++;
        if (runLen > bestLen) {
          bestStart = runStart;
          bestLen = runLen;
        }
      } else {
        runLen = 0;
      }
    }

    if (bestLen < 2) {
      return false;
    }

    const uint8_t copyLen = bestLen < outSize - 1 ? bestLen : outSize - 1;
    for (uint8_t i = 0; i < copyLen; ++i) {
      out[i] = static_cast<char>(frame.data[bestStart + i]);
    }
    out[copyLen] = '\0';
    return true;
  }

  void trimAudioText(char *text) {
    uint8_t start = 0;
    while (text[start] == ' ') {
      start++;
    }

    if (start > 0) {
      uint8_t i = 0;
      do {
        text[i] = text[start + i];
      } while (text[i++] != '\0');
    }

    uint8_t len = 0;
    while (text[len] != '\0') {
      len++;
    }

    while (len > 0 && text[len - 1] == ' ') {
      text[--len] = '\0';
    }
  }

  bool isFrequencyLikeText(const char *text) {
    bool hasDigit = false;
    bool hasDot = false;
    bool onlyFrequencyChars = true;

    for (uint8_t i = 0; text[i] != '\0'; ++i) {
      const char c = text[i];
      if (c >= '0' && c <= '9') {
        hasDigit = true;
        continue;
      }
      if (c == '.') {
        hasDot = true;
        continue;
      }
      if (c != ' ' && c != 'M' && c != 'H' && c != 'z') {
        onlyFrequencyChars = false;
      }
    }

    return hasDigit && (hasDot || onlyFrequencyChars);
  }

  bool hasStationNameChars(const char *text) {
    for (uint8_t i = 0; text[i] != '\0'; ++i) {
      const char c = text[i];
      if ((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z')) {
        return true;
      }
    }
    return false;
  }

  char asciiLower(char c) {
    if (c >= 'A' && c <= 'Z') {
      return c + ('a' - 'A');
    }
    return c;
  }

  bool textEqualsIgnoreCase(const char *text, const char *expected) {
    uint8_t i = 0;
    while (text[i] != '\0' && expected[i] != '\0') {
      if (asciiLower(text[i]) != asciiLower(expected[i])) {
        return false;
      }
      i++;
    }
    return text[i] == '\0' && expected[i] == '\0';
  }

  bool textContainsIgnoreCase(const char *text, const char *needle) {
    if (needle[0] == '\0') {
      return true;
    }

    for (uint8_t i = 0; text[i] != '\0'; ++i) {
      uint8_t j = 0;
      while (needle[j] != '\0' && text[i + j] != '\0' &&
             asciiLower(text[i + j]) == asciiLower(needle[j])) {
        j++;
      }
      if (needle[j] == '\0') {
        return true;
      }
    }
    return false;
  }

  bool isSourceOnlyAudioText(const char *text) {
    return textContainsIgnoreCase(text, "carplay") ||
           textContainsIgnoreCase(text, "android auto") ||
           textContainsIgnoreCase(text, "bluetooth") ||
           textContainsIgnoreCase(text, "bt audio") ||
           textEqualsIgnoreCase(text, "aux") ||
           textEqualsIgnoreCase(text, "usb") ||
           textEqualsIgnoreCase(text, "sd") ||
           textEqualsIgnoreCase(text, "media") ||
           textEqualsIgnoreCase(text, "ipod");
  }

  bool copyBapAsciiField(const uint8_t *data, uint16_t len, uint16_t start,
                         uint8_t fieldLen, char *out, uint8_t outSize) {
    if (outSize == 0 || start >= len) {
      return false;
    }

    const uint16_t available = len - start;
    const uint8_t copyLen = fieldLen < available ? fieldLen : available;
    uint8_t written = 0;

    for (uint8_t i = 0; i < copyLen && written + 1 < outSize; ++i) {
      const uint8_t c = data[start + i];
      if (c >= 0x20 && c <= 0x7E) {
        out[written++] = static_cast<char>(c);
      }
    }

    out[written] = '\0';
    trimAudioText(out);
    return out[0] != '\0';
  }

  void setAudioLines(const char *top, const char *bottom) {
    copyAudioLine(audioLine1, top);
    copyAudioLine(audioLine2, bottom);
  }

  bool setAudioSourceOnlyLine(const char *source) {
    if (!isSourceOnlyAudioText(source)) {
      return false;
    }

    const bool changed = strcmp(source, audioLine1) != 0 ||
                         audioLine2[0] != '\0' || lastFrequencyText[0] != '\0';
    setAudioLines(source, "");
    copyAudioLine(lastFrequencyText, "");
    return changed;
  }

  void requestDdpRedrawIfTarget(DdpTarget target) {
    if (ddpTarget != target) {
      return;
    }

    if (target == DdpTarget::Audio && !audioPageActivelyShowing()) {
      return;
    }

    if (target == DdpTarget::Navigation && !navPageActivelyShowing()) {
      return;
    }

    if (target == DdpTarget::Navigation || audioPageActivelyShowing()) {
      requestDdpRedraw();
    }
  }

  void setNavLines(const char *top, const char *bottom) {
    const bool changed =
        strcmp(navLine1, top) != 0 || strcmp(navLine2, bottom) != 0;
    copyAudioLine(navLine1, top);
    copyAudioLine(navLine2, bottom);
    if (changed) {
      navTextUpdates++;
      requestDdpRedrawIfTarget(DdpTarget::Navigation);
    }
  }

  void buildNavTopLine(const char *distance, const char *maneuver, char *out,
                       uint8_t outSize) {
    if (outSize == 0) {
      return;
    }

    if (distance == nullptr || distance[0] == '\0') {
      copyAudioLine(out, maneuver != nullptr && maneuver[0] != '\0' ? maneuver
                                                                    : "NAV");
      return;
    }

    if (maneuver == nullptr || maneuver[0] == '\0') {
      copyAudioLine(out, distance);
      return;
    }

    snprintf(out, outSize, "%s %s", distance, maneuver);
  }

  const char *navMainElementName(uint8_t value) {
    switch (value) {
    case 0x0B:
      return "FOLLOW";
    case 0x0C:
      return "LANE";
    case 0x0D:
      return "TURN";
    case 0x0E:
      return "MAIN";
    case 0x0F:
      return "EXIT R";
    case 0x10:
      return "EXIT L";
    case 0x11:
      return "SR R";
    case 0x12:
      return "SR L";
    case 0x13:
      return "FORK2";
    case 0x14:
      return "FORK3";
    case 0x19:
      return "UTURN";
    case 0x1C:
      return "PREP";
    default:
      return nullptr;
    }
  }

  const char *navDirectionLabel(uint8_t value) {
    switch (value) {
    case 0x00:
      return "STRAIGHT";
    case 0x20:
      return "SLIGHT L";
    case 0x40:
      return "LEFT";
    case 0x60:
      return "SHARP L";
    case 0x80:
      return "UTURN";
    case 0xA0:
      return "SHARP R";
    case 0xC0:
      return "RIGHT";
    case 0xE0:
      return "SLIGHT R";
    default:
      return nullptr;
    }
  }

  NavManeuverDescriptor
  decodeNavManeuverDescriptor(const BapDecodedFrame &frame) {
    NavManeuverDescriptor descriptor = {false, 0xFF, 0xFF, 0xFF, 0xFF};

    // Navigation_SD function 23 serializes Maneuver_1 as
    // MainElement, Direction, Z_LevelGuidance, then a length-prefixed
    // Sidestreets string. CarPlay/Android Auto and PQ NavSD may also wrap it
    // in a 2-byte or 4-byte BAP ArrayHeader (StatusArray).
    if (frame.port != 23 || frame.len < 4) {
      return descriptor;
    }

    const uint8_t offsets[] = {0, 4, 2};
    for (uint8_t off : offsets) {
      if (static_cast<uint16_t>(off + 4) > frame.len)
        continue;
      const uint8_t mainEl = frame.data[off];
      const uint8_t dir = frame.data[off + 1];
      const uint8_t zLvl = frame.data[off + 2];
      const uint8_t sidestreetLen = frame.data[off + 3];
      if (off == 0 && mainEl == 0x00 && frame.len >= 8)
        continue;
      if (mainEl <= 0x33 &&
          static_cast<uint16_t>(off + 4 + sidestreetLen) <= frame.len &&
          (off == 0 || mainEl != 0x00)) {
        descriptor.valid = true;
        descriptor.mainElement = mainEl;
        descriptor.direction = dir;
        descriptor.zLevel = zLvl;
        descriptor.sidestreetLen = sidestreetLen;
        return descriptor;
      }
    }
    return descriptor;
  }

  static void wrapStreetTwoLines(const char *src, char *line1, uint8_t sz1,
                                 char *line2, uint8_t sz2) {
    line1[0] = '\0';
    line2[0] = '\0';
    if (!src || src[0] == '\0' || sz1 < 2 || sz2 < 2) return;
    const size_t max1 = sz1 - 1;
    const size_t len = strlen(src);
    if (len <= max1) {
      memcpy(line1, src, len + 1);
      return;
    }
    size_t split = max1;
    for (size_t i = max1; i > 0; i--) {
      if (src[i] == ' ') {
        split = i;
        break;
      }
    }
    memcpy(line1, src, split);
    line1[split] = '\0';
    const char *rest = src + split;
    while (*rest == ' ') rest++;
    const size_t rlen = strlen(rest);
    const size_t max2 = static_cast<size_t>(sz2 - 1);
    const size_t copy2 = rlen < max2 ? rlen : max2;
    memcpy(line2, rest, copy2);
    line2[copy2] = '\0';
  }

  void refreshNavLines() {
    char topLine[AUDIO_LINE_MAX] = "";
    char bottomLine[AUDIO_LINE_MAX] = "";

    if (navRouteActive) {
      const char *street = navNextStreetText[0] != '\0'
                               ? navNextStreetText
                               : navCurrentStreetText;
      if (navDistanceText[0] != '\0' || navManeuverText[0] != '\0') {
        buildNavTopLine(navDistanceText, navManeuverText, topLine,
                        sizeof(topLine));
        copyAudioLine(bottomLine, street[0] != '\0' ? street : "Guidance active");
      } else if (navNextStreetText[0] != '\0' && navCurrentStreetText[0] != '\0' &&
                 strcmp(navNextStreetText, navCurrentStreetText) != 0) {
        copyAudioLine(topLine, navNextStreetText);
        copyAudioLine(bottomLine, navCurrentStreetText);
      } else if (street[0] != '\0') {
        wrapStreetTwoLines(street, topLine, sizeof(topLine), bottomLine,
                           sizeof(bottomLine));
      } else {
        copyAudioLine(topLine, "Guidance active");
      }
    } else {
      copyAudioLine(topLine, "Waiting route");
    }

    setNavLines(topLine, bottomLine);
  }

  void formatNavManeuver(uint8_t mainElement, uint8_t direction, char *out,
                         uint8_t outSize) {
    if (outSize == 0) {
      return;
    }

    if (mainElement == 0xFF || direction == 0xFF || !navShowManeuverCodes) {
      out[0] = '\0';
      return;
    }

    char mainCode[3] = {};
    char directionCode[3] = {};
    formatHexByte(mainElement, mainCode);
    formatHexByte(direction, directionCode);
    snprintf(out, outSize, "E%s D%s", mainCode, directionCode);
  }

  void rebuildNavManeuverText() {
    formatNavManeuver(navManeuverMainElement, navManeuverDirection,
                      navManeuverText, sizeof(navManeuverText));
    refreshNavLines();
  }

  void formatNavDistance(uint16_t rawFeet, uint8_t unitHint, char *out,
                         uint8_t outSize) {
    if (outSize == 0) {
      return;
    }

    if (rawFeet == 0) {
      copyAudioLine(out, "NOW");
      return;
    }

    // Live BAP_NAVI port 16 behaves like a big-endian distance in feet.
    // The third byte is kept as a future unit/status hint; for now we display a
    // human-friendly distance.
    (void)unitHint;
    if (rawFeet >= 1000) {
      const uint16_t tenths =
          (static_cast<uint32_t>(rawFeet) * 10UL + 2640UL) / 5280UL;
      snprintf(out, outSize, "%u.%u mi", tenths / 10, tenths % 10);
    } else {
      snprintf(out, outSize, "%u ft", rawFeet);
    }
  }

  bool updateNavRouteActive(const BapDecodedFrame &frame) {
    if (frame.port != 17 || frame.len < 1) {
      return false;
    }

    const bool newRouteActive = frame.data[0] != 0x00;
    if (newRouteActive != navRouteActive) {
      navRouteActive = newRouteActive;
      if (!navRouteActive) {
        copyAudioLine(navDistanceText, "");
        copyAudioLine(navManeuverText, "");
        copyAudioLine(navCurrentStreetText, "");
        copyAudioLine(navNextStreetText, "");
        navManeuverMainElement = 0xFF;
        navManeuverDirection = 0xFF;
        navManeuverZLevel = 0xFF;
      }
      refreshNavLines();
      applyAutomaticDdpPriority();
    }
    return true;
  }

  void formatPqBapDistance(uint32_t value, uint8_t unit, char *out,
                           uint8_t outSize) {
    if (outSize == 0)
      return;
    if (value == 0xFFFFFFFFu || unit == 0xFFu) {
      out[0] = '\0';
      return;
    }
    if (value == 0u) {
      copyAudioLine(out, "NOW");
      return;
    }
    switch (unit) {
    case 0: // meters
      if (value >= 1000u)
        snprintf(out, outSize, "%u.%u km", static_cast<unsigned>(value / 1000u),
                 static_cast<unsigned>((value % 1000u) / 100u));
      else
        snprintf(out, outSize, "%u m", static_cast<unsigned>(value));
      break;
    case 1: // km (tenths)
      snprintf(out, outSize, "%u.%u km", static_cast<unsigned>(value / 10u),
               static_cast<unsigned>(value % 10u));
      break;
    case 2: // yards
      snprintf(out, outSize, "%u yd", static_cast<unsigned>(value));
      break;
    case 3: // feet
      if (value >= 1000u) {
        const uint32_t tenths = (value * 10u + 2640u) / 5280u;
        snprintf(out, outSize, "%u.%u mi", static_cast<unsigned>(tenths / 10u),
                 static_cast<unsigned>(tenths % 10u));
      } else {
        snprintf(out, outSize, "%u ft", static_cast<unsigned>(value));
      }
      break;
    case 4: // miles (tenths)
      snprintf(out, outSize, "%u.%u mi", static_cast<unsigned>(value / 10u),
               static_cast<unsigned>(value % 10u));
      break;
    case 5: // quarter-miles
      snprintf(out, outSize, "%u.%u mi", static_cast<unsigned>(value / 4u),
               static_cast<unsigned>((value % 4u) * 25u / 10u));
      break;
    case 6: // km (integer)
      snprintf(out, outSize, "%u km", static_cast<unsigned>(value));
      break;
    case 7: // miles (integer)
      snprintf(out, outSize, "%u mi", static_cast<unsigned>(value));
      break;
    default:
      snprintf(out, outSize, "%u", static_cast<unsigned>(value));
      break;
    }
  }

  bool updateNavDistance(const BapDecodedFrame &frame) {
    if ((frame.port != 16 || frame.len < 3) &&
        (frame.port != 18 || frame.len < 5)) {
      return false;
    }

    char distance[AUDIO_LINE_MAX] = {};
    if (frame.port == 18) {
      // PQ NavSD fct 18 (DistanceToNextManeuver): uint32 LE distance + unit byte.
      const uint32_t rawDist =
          static_cast<uint32_t>(frame.data[0]) |
          (static_cast<uint32_t>(frame.data[1]) << 8) |
          (static_cast<uint32_t>(frame.data[2]) << 16) |
          (static_cast<uint32_t>(frame.data[3]) << 24);
      formatPqBapDistance(rawDist, frame.data[4], distance, sizeof(distance));
    } else {
      const uint16_t rawDistance =
          (static_cast<uint16_t>(frame.data[0]) << 8) | frame.data[1];
      formatNavDistance(rawDistance, frame.data[2], distance, sizeof(distance));
    }
    if (strcmp(distance, navDistanceText) != 0) {
      copyAudioLine(navDistanceText, distance);
      if (navRouteActive) refreshNavLines();
    }
    return true;
  }

  bool updateNavStreetText(const BapDecodedFrame &frame) {
    if (frame.port != 19 && frame.port != 20) {
      return false;
    }

    if (frame.len < 2) {
      return true;
    }

    if (frame.data[0] == 0) {
      char *target =
          frame.port == 20 ? navNextStreetText : navCurrentStreetText;
      if (target[0] != '\0') {
        copyAudioLine(target, "");
        if (navRouteActive) refreshNavLines();
      }
      return true;
    }

    char street[NAV_STREET_MAX] = {};
    if (!copyBapAsciiField(frame.data, frame.len, 1, frame.data[0], street,
                           sizeof(street))) {
      return true;
    }

    char *target = frame.port == 20 ? navNextStreetText : navCurrentStreetText;
    if (strcmp(street, target) != 0) {
      const size_t slen = strlen(street);
      const size_t copyLen = slen < (NAV_STREET_MAX - 1) ? slen : (NAV_STREET_MAX - 1);
      memcpy(target, street, copyLen);
      target[copyLen] = '\0';
      if (navRouteActive) refreshNavLines();
    }
    return true;
  }

  bool updateNavManeuver(const BapDecodedFrame &frame) {
    if (frame.port != 23 || frame.len < 4) {
      return false;
    }

    const NavManeuverDescriptor descriptor = decodeNavManeuverDescriptor(frame);

    if (!descriptor.valid) {
      if (navManeuverText[0] != '\0' || navManeuverMainElement != 0xFF ||
          navManeuverDirection != 0xFF) {
        navManeuverMainElement = 0xFF;
        navManeuverDirection = 0xFF;
        navManeuverZLevel = 0xFF;
        copyAudioLine(navManeuverText, "");
        refreshNavLines();
      }
      return true;
    }

    if (descriptor.mainElement != navManeuverMainElement ||
        descriptor.direction != navManeuverDirection ||
        descriptor.zLevel != navManeuverZLevel) {
      navManeuverMainElement = descriptor.mainElement;
      navManeuverDirection = descriptor.direction;
      navManeuverZLevel = descriptor.zLevel;
      formatNavManeuver(navManeuverMainElement, navManeuverDirection,
                        navManeuverText, sizeof(navManeuverText));
      navManeuverUpdates++;
      refreshNavLines();
    }
    return true;
  }

  void clearNavText() {
    navRouteActive = false;
    copyAudioLine(navDistanceText, "");
    copyAudioLine(navManeuverText, "");
    copyAudioLine(navCurrentStreetText, "");
    copyAudioLine(navNextStreetText, "");
    navManeuverMainElement = 0xFF;
    navManeuverDirection = 0xFF;
    navManeuverZLevel = 0xFF;
    setNavLines("NAV", "Waiting route");
    applyAutomaticDdpPriority();
  }

  void updateNavTextFromBap(const BapDecodedFrame &frame) {
    if (!navTranslateEnabled || frame.canId != BAP_NAVI_CAN_ID ||
        frame.node != 50) {
      return;
    }

    if (frame.opcode != 3 && frame.opcode != 4) {
      return;
    }

    if (updateNavRouteActive(frame)) {
      return;
    }
    if (updateNavDistance(frame)) {
      return;
    }
    if (updateNavManeuver(frame)) {
      return;
    }
    updateNavStreetText(frame);
  }

  bool updateAudioFromPort21(const BapDecodedFrame &frame) {
    if (frame.canId != BAP_AUDIO_CAN_ID || frame.opcode != 4 ||
        frame.node != 49 || frame.port != 21 || frame.len < 2) {
      return false;
    }

    bool changed = false;
    char firstField[AUDIO_LINE_MAX] = {};
    char secondField[AUDIO_LINE_MAX] = {};
    char thirdField[AUDIO_LINE_MAX] = {};
    bool firstFieldIsFrequency = false;
    bool hasFirstField = false;
    bool hasSecondField = false;
    bool hasThirdField = false;

    // Port 21 carries a frequency field first. Observed layout:
    // [firstBlockLen] [freq/source ASCII] [optional status bytes] [titleLen]
    // [title] [artistLen] [artist] ... FM frequency frames include non-ASCII
    // status bytes in the first block, while source labels like "Apple CarPlay"
    // use the whole first block as text.
    if (frame.data[0] > 0) {
      hasFirstField = copyBapAsciiField(frame.data, frame.len, 1, frame.data[0],
                                        firstField, sizeof(firstField));
      firstFieldIsFrequency = hasFirstField && isFrequencyLikeText(firstField);
    }

    const uint16_t titleLenIndex = frame.data[0] + 1;
    const bool hasStatusTail =
        frame.len >= 3 && frame.data[frame.len - 3] == 0x01 &&
        frame.data[frame.len - 2] == 0x00 && frame.data[frame.len - 1] == 0x00;

    if (titleLenIndex < frame.len) {
      const uint8_t titleLen = frame.data[titleLenIndex];
      hasSecondField =
          titleLen > 0 &&
          copyBapAsciiField(frame.data, frame.len, titleLenIndex + 1, titleLen,
                            secondField, sizeof(secondField));

      const uint16_t artistLenIndex = titleLenIndex + 1 + titleLen;
      if (artistLenIndex < frame.len) {
        const uint8_t artistLen = frame.data[artistLenIndex];
        hasThirdField =
            artistLen > 0 &&
            copyBapAsciiField(frame.data, frame.len, artistLenIndex + 1,
                              artistLen, thirdField, sizeof(thirdField));
      }
    }

    if (firstFieldIsFrequency) {
      if (strcmp(firstField, audioLine2) != 0) {
        copyAudioLine(audioLine2, firstField);
        changed = true;
      }

      if (strcmp(firstField, lastFrequencyText) != 0) {
        copyAudioLine(audioLine1, "AUDIO");
        copyAudioLine(lastFrequencyText, firstField);
        changed = true;
      }

      if (hasSecondField && strcmp(secondField, audioLine1) != 0) {
        copyAudioLine(audioLine1, secondField);
        changed = true;
      }
    } else if (hasFirstField && hasStatusTail && !hasSecondField && !hasThirdField) {
      if (strcmp(firstField, audioLine1) != 0 || audioLine2[0] != '\0' ||
          lastFrequencyText[0] != '\0') {
        setAudioLines(firstField, "");
        copyAudioLine(lastFrequencyText, "");
        changed = true;
      }
    } else if (hasSecondField) {
      if (strcmp(secondField, audioLine1) != 0) {
        copyAudioLine(audioLine1, secondField);
        changed = true;
      }
      if (hasFirstField && strcmp(firstField, audioLine2) != 0) {
        copyAudioLine(audioLine2, firstField);
        copyAudioLine(lastFrequencyText, "");
        changed = true;
      }
    } else if (hasFirstField && isSourceOnlyAudioText(firstField)) {
      if (setAudioSourceOnlyLine(firstField)) {
        changed = true;
      }
    } else if (hasFirstField && hasStationNameChars(firstField)) {
      if (strcmp(firstField, audioLine1) != 0) {
        copyAudioLine(audioLine1, firstField);
        changed = true;
      }
    }

    if (changed) {
      audioTextUpdates++;

      requestDdpRedrawIfTarget(DdpTarget::Audio);
      if (firstFieldIsFrequency && firstField[0] != '\0') {
      }
    }

    return true;
  }

  void updateAudioTextFromBap(const BapDecodedFrame &frame) {
    if (!audioTranslateEnabled || frame.canId != BAP_AUDIO_CAN_ID) {
      return;
    }

    if (updateAudioFromPort21(frame)) {
      return;
    }

    char text[AUDIO_LINE_MAX] = {};
    if (!extractPrintableBapText(frame, text, sizeof(text))) {
      return;
    }
    trimAudioText(text);

    if (text[0] == '\0') {
      return;
    }

    if (isFrequencyLikeText(text)) {
      if (strcmp(text, audioLine2) == 0) {
        return;
      }
      if (strcmp(text, lastFrequencyText) != 0) {
        copyAudioLine(audioLine1, "AUDIO");
        copyAudioLine(lastFrequencyText, text);
      }
      copyAudioLine(audioLine2, text);
    } else if (isSourceOnlyAudioText(text)) {
      if (!setAudioSourceOnlyLine(text)) {
        return;
      }
    } else if (hasStationNameChars(text)) {
      if (strcmp(text, audioLine1) == 0) {
        return;
      }
      copyAudioLine(audioLine1, text);
    } else {
      return;
    }

    audioTextUpdates++;

    requestDdpRedrawIfTarget(DdpTarget::Audio);
  }

  bool isDimmingFrame(const CAN_message_t &msg) {
    return msg.id == DIMMING_CAN_ID && msg.len == DIMMING_FRAME_LEN;
  }

  bool isLightsOffDimmingFrame(const CAN_message_t &msg) {
    return isDimmingFrame(msg) && msg.buf[0] == 0x00 && msg.buf[1] == 0x00 &&
           msg.buf[2] == 0x00;
  }

  bool isDashDimmerFrame(const CAN_message_t &msg) {
    return isDimmingFrame(msg) && msg.buf[0] != 0x00 && msg.buf[1] == 0x00 &&
           msg.buf[2] == 0x00;
  }

  uint8_t scaledDimmerBrightness(uint8_t wheelValue) {
    const uint8_t clamped =
        wheelValue < DIMMER_WHEEL_MIN_OBSERVED   ? DIMMER_WHEEL_MIN_OBSERVED
        : wheelValue > DIMMER_WHEEL_MAX_OBSERVED ? DIMMER_WHEEL_MAX_OBSERVED
                                                 : wheelValue;
    const uint8_t low = nightBrightness < lightsOnMaxBrightness
                            ? nightBrightness
                            : lightsOnMaxBrightness;
    const uint8_t high = nightBrightness < lightsOnMaxBrightness
                             ? lightsOnMaxBrightness
                             : nightBrightness;
    const uint16_t inputSpan =
        DIMMER_WHEEL_MAX_OBSERVED - DIMMER_WHEEL_MIN_OBSERVED;
    const uint16_t outputSpan = high - low;
    return low + ((static_cast<uint16_t>(clamped - DIMMER_WHEEL_MIN_OBSERVED) *
                       outputSpan +
                   inputSpan / 2) /
                  inputSpan);
  }

  bool needsDimmingRewrite(const CAN_message_t &msg) {
    return isLightsOffDimmingFrame(msg) ||
           ((dimmerMirrorEnabled || dimmerScaleEnabled) &&
            isDashDimmerFrame(msg));
  }

  void rewriteDimmingFrame(CAN_message_t &msg) {
    if (!needsDimmingRewrite(msg)) {
      return;
    }

    if (isLightsOffDimmingFrame(msg)) {
      msg.buf[BRIGHTNESS_BYTE_INDEX] = dayBrightness;
    } else if (dimmerScaleEnabled) {
      msg.buf[BRIGHTNESS_BYTE_INDEX] = scaledDimmerBrightness(msg.buf[0]);
    } else {
      msg.buf[BRIGHTNESS_BYTE_INDEX] = msg.buf[0];
    }
  }

public:
  struct Output {
    Frame frame;
    uint32_t afterMs;
  };
  Output pending[64]{};
  unsigned count = 0;
  bool overflow = false;
  enum class ChannelMode : uint8_t { SingleAuto = 0, AudioOnly = 1, NavOnly = 2 };
  void setChannelMode(ChannelMode mode) {
    channelMode = static_cast<uint8_t>(mode);
    if (mode == ChannelMode::AudioOnly) {
      ddpTarget = DdpTarget::Audio;
    } else if (mode == ChannelMode::NavOnly) {
      ddpTarget = DdpTarget::Navigation;
    }
  }
  void start(uint32_t t) {
    coldStartMs = now = t;
    if (channelMode == 2) {
      ddpTarget = DdpTarget::Navigation;
      if (navRouteActive) ddpStart();
      else ddpStop();
    } else {
      ddpStart();
    }
  }
  void tick(uint32_t t) {
    if (!overflow) {
      now = t;
      ddpTick();
    }
  }
  void drained() {
    count = 0;
    offset = 0;
  }
  bool navVisible() { return navPageActivelyShowing(); }
  bool audioVisible() const {
    return !pageHidden && ddpRenderedPageValid && ddpState == DdpState::Ready &&
           ddpRenderedTarget == DdpTarget::Audio && !navRouteActive;
  }
  struct Diag {
    uint8_t state;
    uint8_t target;
    bool enabled;
    bool hidden;
    bool valid;
    bool navActive;
  };
  Diag diag() const {
    return Diag{static_cast<uint8_t>(ddpState), static_cast<uint8_t>(ddpTarget),
                ddpEnabled, pageHidden, ddpRenderedPageValid, navRouteActive};
  }
  void observe(uint32_t t, const Frame &f) {
    now = t;
    if (overflow || f.len > 8 || f.len == 0)
      return;
    if (f.id == 0x681 || f.id == 0x683) {
      handleDdpVehicleFrame(f);
      return;
    }
    if ((f.id != BAP_AUDIO_CAN_ID && f.id != BAP_NAVI_CAN_ID) || f.len < 2)
      return;
    BapDecodedFrame d{};
    if (decodeBapFrame(f, d)) {
      if (f.id == BAP_AUDIO_CAN_ID)
        updateAudioTextFromBap(d);
      else
        updateNavTextFromBap(d);
    }
  }
  // DSIBAP already supplies a complete status property before CAN segmentation.
  bool observeProperty(uint32_t t, unsigned unit, unsigned port,
                       const uint8_t *data, unsigned size) {
    if (overflow || !data || !size || size>BAP_PAYLOAD_MAX ||
        !((unit==49 && port==21) || (unit==50 && (port==16 || port==17 ||
           port==18 || port==19 || port==20 || port==23)))) return false;
    now=t;
    BapDecodedFrame d{};
    d.canId=unit==49 ? BAP_AUDIO_CAN_ID : BAP_NAVI_CAN_ID;
    d.opcode=4;
    d.node=unit;
    d.port=port;
    d.len=size;
    memcpy(d.data,data,size);
    if (unit==49) updateAudioTextFromBap(d);
    else updateNavTextFromBap(d);
    return true;
  }
  bool localInput(Frame &f) {
    if (overflow || f.len > 8 || !f.len)
      return false;
    if (needsDimmingRewrite(f)) {
      rewriteDimmingFrame(f);
      return true;
    }
    return rewriteSteeringButtonsForAudioPage(f);
  }
};
} // namespace legacy
