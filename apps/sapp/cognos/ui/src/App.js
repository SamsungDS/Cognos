import React, { useState, useEffect } from "react";
import { Route, BrowserRouter, Routes, Navigate } from "react-router-dom";
import "./App.css";
import "bootstrap/dist/css/bootstrap.min.css";
import Header from "./components/Header";
import SideBar from "./components/SideBar";
import Metrics from "./pages/Metrics";
import Dashboard from "./pages/Dashboard";
import About from "./pages/About";
import Jobs from "./pages/Jobs";
import Events from './pages/Events';
import Developer from "./pages/Developer";
import DeviceStats from './pages/DeviceStats';
import DownloadArtifacts from "./pages/DownloadArtifacts";
import { EventsProvider } from './contexts/EventsContext';
import * as constants from './constant';

const apiEndpoint = constants.Configs.api_endpoint;
// this Entry Point of Application
function App() {
  const [downloadMode, setDownloadMode] = useState(false);
  // istanbul ignore next
  useEffect(() => {
    const checkArtifacts = async () => {
      try {
        const res = await fetch(`${apiEndpoint}/list_artifact`, {
          mode: 'cors',
          method: 'GET',
          headers: {
            'Content-Type': 'application/json',
            'accept': 'application/json',
            'Access-Control-Allow-Origin': '*'
          },
        });
        if (res.ok) setDownloadMode(true);
      } catch {
        setDownloadMode(false);
      }
    };
    checkArtifacts();
  }, []);

  // Download mode: render without EventsProvider — stops all other API calls
  // istanbul ignore next
  if (downloadMode) {
    return (
      <BrowserRouter>
        <Routes>
          <Route
            path="/"
            element={
              <div className="grid-container">
                <Header />
                <DownloadArtifacts />
              </div>
            }
          />
          <Route
            path="/download-artifacts"
            element={
              <div className="grid-container">
                <Header />
                <DownloadArtifacts />
              </div>
            }
          />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    );
  }
  return (
    <EventsProvider>
      <BrowserRouter>
        <Routes>
              <Route path="/" element={<Navigate to="/dashboard" replace />} />

              <Route
                path="/dashboard"
                element={
                  <div className="grid-container">
                    <Header />
                    <SideBar><Dashboard /></SideBar>
                  </div>
                }
              />

              <Route
                path="/metrics"
                element={
                  <div className="grid-container">
                    <Header />
                    <SideBar><Metrics /></SideBar>
                  </div>
                }
              />

              <Route
                path="/device-stats"
                element={
                  <div className="grid-container">
                    <Header />
                    <SideBar><DeviceStats /></SideBar>
                  </div>
                }
              />

              <Route
                path="/application_view"
                element={
                  <div className="grid-container">
                    <Header />
                    <SideBar><Jobs /></SideBar>
                  </div>
                }
              />

              <Route
                path="/events"
                element={
                  <div className="grid-container">
                    <Header />
                    <SideBar><Events /></SideBar>
                  </div>
                }
              />

              <Route
                path="/developer"
                element={
                  <div className="grid-container">
                    <Header />
                    <SideBar><Developer /></SideBar>
                  </div>
                }
              />

              <Route
                path="/about"
                element={
                  <div className="grid-container">
                    <Header />
                    <SideBar><About /></SideBar>
                  </div>
                }
              />
        </Routes>
      </BrowserRouter>
    </EventsProvider>
  );
}

export default App;