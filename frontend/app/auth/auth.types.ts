export type ChildGender = "male" | "female" | "undisclosed";

export interface AuthChildProfile {
  id: string;
  name: string;
  age: number;
  gender: ChildGender;
}

export interface AuthUser {
  id: string;
  email: string;
}

export interface CurrentUserResponse {
  user: AuthUser;
  children: AuthChildProfile[];
}

export interface ConsentInput {
  terms_agreed: boolean;
  privacy_agreed: boolean;
  privacy_policy_acknowledged: boolean;
  voice_data_agreed: boolean;
  camera_data_agreed: boolean;
  learning_data_agreed: boolean;
  analytics_agreed: boolean;
  guardian_consent_confirmed: boolean;
}

export interface SignupRequest {
  email: string;
  password: string;
  child: {
    name: string;
    age: number;
    gender: ChildGender;
  };
  consents: ConsentInput;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface LoginResponse {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
  user: AuthUser;
}

