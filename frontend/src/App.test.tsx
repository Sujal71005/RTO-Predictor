import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { OutcomeBadge, RiskBadge, formatINR } from "./components/RiskBadge";
import { AuthProvider } from "./hooks/useAuth";
import { LoginPage } from "./pages/LoginPage";

describe("Frontend core components and auth workflow", () => {
  it("renders RiskBadge and OutcomeBadge correctly", () => {
    render(
      <div>
        <RiskBadge category="HIGH" />
        <RiskBadge category="LOW" />
        <OutcomeBadge status="cancelled_pre_shipment" />
      </div>
    );
    expect(screen.getByText("HIGH")).toBeInTheDocument();
    expect(screen.getByText("LOW")).toBeInTheDocument();
    expect(screen.getByText("cancelled pre shipment")).toBeInTheDocument();
  });

  it("formats INR currency cleanly", () => {
    expect(formatINR(1250.5)).toContain("1,250.5");
  });

  it("toggles between Sign In and Seller Registration on LoginPage", () => {
    render(
      <AuthProvider>
        <MemoryRouter>
          <LoginPage />
        </MemoryRouter>
      </AuthProvider>
    );
    expect(screen.getByText("AI-Based RTO Risk Predictor")).toBeInTheDocument();
    expect(screen.getByPlaceholderText("seller@example.com")).toBeInTheDocument();

    fireEvent.click(screen.getByText("Register"));
    expect(screen.getByPlaceholderText("UrbanCraft D2C")).toBeInTheDocument();
    expect(screen.getByText("Create Seller Account")).toBeInTheDocument();
  });
});
