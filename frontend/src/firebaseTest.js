import { signInWithEmailAndPassword } from "firebase/auth";
import { auth } from "./firebase";

export async function testFirebaseLogin(email, password) {
  try {
    const userCredential = await signInWithEmailAndPassword(
      auth,
      email,
      password
    );

    console.log("Firebase connected successfully!");
    console.log("User UID:", userCredential.user.uid);

    return userCredential.user;
  } catch (error) {
    console.error("Firebase login failed:", error.code);
    throw error;
  }
}