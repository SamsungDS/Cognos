import React from 'react';
import { NavLink } from 'react-router-dom'
import { Cpu } from 'lucide-react';
import { ReactComponent as DashboardIcon } from '../assets/icons/DashboardIcon.svg';
import { ReactComponent as MetricsIcon } from '../assets/icons/ChartIcon.svg';
import { ReactComponent as AboutIcon } from '../assets/icons/AboutIcon.svg';
import { ReactComponent as AutotierIcon } from '../assets/icons/AutoTierIcon.svg';
import { ReactComponent as BeakerIcon } from '../assets/icons/Beaker.svg';
import NotificationBell from './NotificationBell';

// Sider Bar Component is used for show navigation icon to pages
const SideBar = ({ children }) => {
  const menuItem = [
    {
      path: "/",
      icon: <DashboardIcon />,
      datatestid: 'menu-item-0'
    },
    {
      path: "/metrics",
      icon: <MetricsIcon />,
      datatestid: 'menu-item-2'
    },
    {
      path: "/device-stats",
      icon: <Cpu />,
      datatestid: 'menu-item-6'
    },
    {
      path: "/application_view",
      icon: <AutotierIcon />,
      datatestid: 'menu-item-3'
    },
    {
      path: "/events",
      icon: <NotificationBell />,
      datatestid: 'menu-item-4'
    },
    {
      path: "/about",
      icon: <AboutIcon />,
      datatestid: 'menu-item-5'
    },
    {
      path: "/developer",
      icon: <BeakerIcon />,
      datatestid: 'menu-item-6'
    }
  ];

  return (
    <>
      <div className='sidebar-container' style={{ width: "50px" }} id='side-bar-id' data-testid='sidebar-container'>
        <div style={{ width: "50px" }} className='sidebar'>
          {
            menuItem.map((item) => (
              <NavLink to={item.path} key={item.datatestid} activeclassname="active" className="link">
                <div className='icon' data-testid={item.datatestid}>
                  {item.icon}
                </div>
              </NavLink>
            ))
          }
        </div>
      </div>
      {children}
    </>
  );
}

export default SideBar;