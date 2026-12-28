import { AuthPageFrame } from "@/components/auth/AuthPageFrame";
import { LoginForm } from "@/components/auth/LoginForm";

export const metadata = { title: "Sign in — TheoCorpus" };

export default function LoginPage() {
  return (
    <AuthPageFrame subtitle="Search Scripture and the texts of the Catholic tradition">
      <LoginForm />
    </AuthPageFrame>
  );
}
