import { SignIn, SignUp } from "@clerk/react";

const Wrap = ({ children, testId }) => (
  <div data-testid={testId} className="flex min-h-[60vh] items-center justify-center py-6">{children}</div>
);

export const SignInPage = () => (
  <Wrap testId="sign-in-page"><SignIn routing="path" path="/sign-in" signUpUrl="/sign-up" withSignUp /></Wrap>
);

export const SignUpPage = () => (
  <Wrap testId="sign-up-page"><SignUp routing="path" path="/sign-up" signInUrl="/sign-in" /></Wrap>
);
