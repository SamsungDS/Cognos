import React from 'react';
import { render, screen } from '@testing-library/react';
import { BrowserRouter } from 'react-router-dom';
import '@testing-library/jest-dom';
import SideBar from '../components/SideBar.js';

// Mock the SVG components

jest.mock('../assets/icons/DashboardIcon.svg', () => ({
  ReactComponent: () => <div data-testid="dashboard-icon">Dashboard Icon</div>
}));

jest.mock('../assets/icons/ChartIcon.svg', () => ({
  ReactComponent: () => <div data-testid="metrics-icon">Metrics Icon</div>
}));

jest.mock('../assets/icons/AboutIcon.svg', () => ({
  ReactComponent: () => <div data-testid="about-icon">About Icon</div>
}));

jest.mock('../assets/icons/AutoTierIcon.svg', () => ({
  ReactComponent: () => <div data-testid="autotier-icon">AutoTier Icon</div>
}));

// Test wrapper component to provide Router
const TestWrapper = ({ children }) => (
  <BrowserRouter>
    {children}
  </BrowserRouter>
);

describe('SideBar Component', () => {
  it('renders sidebar container with correct structure', () => {
    render(
      <TestWrapper>
        <SideBar />
      </TestWrapper>
    );

    const sidebarContainer = screen.getByTestId('sidebar-container');
    expect(sidebarContainer).toBeInTheDocument();
    expect(sidebarContainer).toHaveAttribute('id', 'side-bar-id');
    expect(sidebarContainer).toHaveStyle('width: 50px');

    const sidebar = sidebarContainer.querySelector('.sidebar');
    expect(sidebar).toBeInTheDocument();
    expect(sidebar).toHaveStyle('width: 50px');
  });

  it('renders every menu item without requiring a login', () => {
    render(
      <TestWrapper>
        <SideBar />
      </TestWrapper>
    );

    expect(screen.getAllByRole('link')).toHaveLength(7);
    expect(screen.getByTestId('menu-item-0')).toBeInTheDocument(); // Dashboard
    expect(screen.getByTestId('menu-item-2')).toBeInTheDocument(); // Metrics
    expect(screen.getByTestId('menu-item-3')).toBeInTheDocument(); // Application view
    expect(screen.getByTestId('menu-item-4')).toBeInTheDocument(); // Events
    expect(screen.getByTestId('menu-item-5')).toBeInTheDocument(); // About
    expect(screen.getAllByTestId('menu-item-6')).toHaveLength(2); // Device stats, Developer
  });

  it('renders correct NavLinks with proper paths', () => {
    render(
      <TestWrapper>
        <SideBar />
      </TestWrapper>
    );

    const hrefs = screen.getAllByRole('link').map(link => link.getAttribute('href'));
    expect(hrefs).toEqual([
      '/',
      '/metrics',
      '/device-stats',
      '/application_view',
      '/events',
      '/about',
      '/developer',
    ]);
    expect(screen.getByRole('link', { name: /dashboard icon/i })).toHaveAttribute('href', '/');
    expect(screen.getByRole('link', { name: /metrics icon/i })).toHaveAttribute('href', '/metrics');
    expect(screen.getByRole('link', { name: /autotier icon/i })).toHaveAttribute('href', '/application_view');
    expect(screen.getByRole('link', { name: /about icon/i })).toHaveAttribute('href', '/about');
  });

  it('applies correct CSS classes to NavLinks', () => {
    render(
      <TestWrapper>
        <SideBar />
      </TestWrapper>
    );

    const links = screen.getAllByRole('link');
    links.forEach(link => {
      expect(link).toHaveClass('link');
    });
  });

  it('renders correct icons for each menu item', () => {
    render(
      <TestWrapper>
        <SideBar />
      </TestWrapper>
    );

    expect(screen.getByTestId('dashboard-icon')).toBeInTheDocument();
    expect(screen.getByTestId('metrics-icon')).toBeInTheDocument();
    expect(screen.getByTestId('autotier-icon')).toBeInTheDocument();
    expect(screen.getByTestId('about-icon')).toBeInTheDocument();
  });

  it('renders children prop when provided', () => {
    const TestChild = () => <div data-testid="test-child">Test Child Content</div>;

    render(
      <TestWrapper>
        <SideBar>
          <TestChild />
        </SideBar>
      </TestWrapper>
    );

    expect(screen.getByTestId('test-child')).toBeInTheDocument();
    expect(screen.getByText('Test Child Content')).toBeInTheDocument();
  });

  it('uses correct test ids for menu items', () => {
    render(
      <TestWrapper>
        <SideBar />
      </TestWrapper>
    );

    const menuItems = ['menu-item-0', 'menu-item-2', 'menu-item-3', 'menu-item-4', 'menu-item-5'];

    menuItems.forEach(testId => {
      expect(screen.getByTestId(testId)).toBeInTheDocument();
      expect(screen.getByTestId(testId)).toHaveClass('icon');
    });
  });
});
