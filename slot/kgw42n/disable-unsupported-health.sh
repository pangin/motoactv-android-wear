#!/system/bin/sh
# MotoManager also owns the watch faces and phone integration. Disable only the
# health components whose sensors the stock MOTOACTV HAL cannot supply.
stamp=/data/system/actv-no-omni-v1
[ ! -f "$stamp" ] || exit 0

for name in DataReceiver HealthActivity HeartRateActivity HeartRateActivityVoice \
    MainActivity NotificationAlarmReceiver NotificationAlarmService PowerupReceiver \
    SensorListenerService UploaderService UserProfileService; do
    result=$(/system/bin/pm disable --user 0 "com.motorola.targetnotif/com.motorola.omni.$name") || exit 1
    case "$result" in
        *'new state: disabled') ;;
        *) exit 1 ;;
    esac
done
: > "$stamp"
