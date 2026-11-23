import React from "react";
import SamsungLogo from "../assets/images/logos/samsung_logo_lettermark_white.PNG";
import { Row, Col } from "react-bootstrap";

// Header Component used for show main title on top of page
const Header = () => {
  return (
    <div className="Header" id="header-container-id">
      <Row>
        <Col>
          <header className="heading">
            <div style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              width: "100%"
            }}>
              <div style={{ display: "flex", alignItems: "center" }}>
                <img
                  src={SamsungLogo}
                  alt="logo"
                  style={{
                    objectFit: "contain",
                    width: 180,
                    margin: 20,
                    marginBottom: 6
                  }}
                />
                <span
                  className="fs-22"
                  style={{
                    marginTop: 14,
                    fontSize: 24
                  }}
                >
                  | &nbsp; &nbsp; Cognos Management Console
                </span>
              </div>
            </div>
          </header>
        </Col>
      </Row>
    </div>
  );
};

export default Header;