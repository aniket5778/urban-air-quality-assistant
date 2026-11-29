import { Capacitor } from "@capacitor/core";
import { PushNotifications } from "@capacitor/push-notifications";

export async function initNativePushNotifications(accessToken: string) {
  if (!Capacitor.isNativePlatform() || !accessToken) return;

  let permStatus = await PushNotifications.checkPermissions();
  if (permStatus.receive === "prompt") {
    permStatus = await PushNotifications.requestPermissions();
  }
  if (permStatus.receive !== "granted") {
    return;
  }

  await PushNotifications.addListener("registration", async (token) => {
    await fetch(`${process.env.NEXT_PUBLIC_API_URL}/api/v1/devices/register`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${accessToken}`,
      },
      body: JSON.stringify({
        fcm_token: token.value,
        platform: Capacitor.getPlatform() === "ios" ? "ios" : "android",
      }),
    });
  });

  await PushNotifications.register();
}
