import { createBrowserRouter, Outlet, RouterProvider } from "react-router-dom";
import { StoreLayout } from "./components/Layout";
import { SignIn, Register } from "./pages/Account";
import Cart from "./pages/Cart";
import Checkout from "./pages/Checkout";
import Home from "./pages/Home";
import { Help, NotFoundPage, Returns } from "./pages/Info";
import { CategoryPage, SearchPage } from "./pages/Listing";
import { Confirmation, MyOrders, OrderDetailPage, TrackOrder } from "./pages/Orders";
import ProductDetail from "./pages/ProductDetail";
import StaffLayout, { StaffHome } from "./components/StaffLayout";
import Restock from "./pages/staff/Restock";
import StaffInventory from "./pages/staff/StaffInventory";
import StaffOrders, { StaffOrderDetail } from "./pages/staff/StaffOrders";
import Suppliers from "./pages/staff/Suppliers";
import { AuthProvider } from "./state/auth";
import { CartProvider } from "./state/cart";
import { CatalogueProvider } from "./state/catalogue";

function Providers() {
  return (
    <AuthProvider>
      <CatalogueProvider>
        <CartProvider>
          <Outlet />
        </CartProvider>
      </CatalogueProvider>
    </AuthProvider>
  );
}

const router = createBrowserRouter([
  {
    element: <Providers />,
    children: [
      {
        element: <StoreLayout />,
        children: [
          { index: true, element: <Home /> },
          { path: "c/:section", element: <CategoryPage /> },
          { path: "search", element: <SearchPage /> },
          { path: "p/:code", element: <ProductDetail /> },
          { path: "cart", element: <Cart /> },
          { path: "checkout", element: <Checkout /> },
          { path: "order/:orderNo/confirmed", element: <Confirmation /> },
          { path: "track", element: <TrackOrder /> },
          { path: "account/orders", element: <MyOrders /> },
          { path: "account/orders/:orderNo", element: <OrderDetailPage /> },
          { path: "sign-in", element: <SignIn /> },
          { path: "register", element: <Register /> },
          { path: "help", element: <Help /> },
          { path: "returns", element: <Returns /> },
          { path: "*", element: <NotFoundPage /> },
        ],
      },
      {
        path: "staff",
        element: <StaffLayout />,
        children: [
          { index: true, element: <StaffHome /> },
          { path: "inventory", element: <StaffInventory /> },
          { path: "restock", element: <Restock /> },
          { path: "suppliers", element: <Suppliers /> },
          { path: "orders", element: <StaffOrders /> },
          { path: "orders/:orderNo", element: <StaffOrderDetail /> },
        ],
      },
    ],
  },
]);

export default function App() {
  return <RouterProvider router={router} />;
}
