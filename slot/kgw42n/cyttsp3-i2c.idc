# Input device configuration for the MOTOACTV's touch screen: a Cypress TrueTouch Gen3
# controller, kernel driver cyttsp3, input device "cyttsp3-i2c".
#
# Android 4.x tells a touch screen from a touch pad by the input property INPUT_PROP_DIRECT,
# which kernels report from 2.6.38 on. The watch's 2.6.32 kernel reports none, and without this
# file Android takes the device for a touch pad that moves a pointer. The slot's board file
# copies this file to /data/system/devices/idc/, where Android looks after /system/usr/idc/.

touch.deviceType = touchScreen
touch.orientationAware = 1
