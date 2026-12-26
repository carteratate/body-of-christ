import { AuthPageFrame } from "@/components/auth/AuthPageFrame";
import { LoginForm } from "@/components/auth/LoginForm";

export const metadata = { title: "Create an account — TheoCorpus" };

export default function SignupPage() {
  return (
    <AuthPageFrame subtitle="Keep your searches, saved passages, and private notes" className="py-8">
      <LoginForm initialMode="sign-up" />
    </AuthPageFrame>
  );
}
