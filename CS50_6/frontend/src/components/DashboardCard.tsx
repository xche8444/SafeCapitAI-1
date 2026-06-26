interface DashboardCardProps {
  title: string;
  children: React.ReactNode;
  className?: string;
  isDark?: boolean;
  headerRight?: React.ReactNode;
}

const DashboardCard = ({ title, children, className = "", isDark = true, headerRight }: DashboardCardProps) => {
  const bgClass = isDark
    ? "bg-gradient-to-b from-[#1C2039] to-[#121626] border-[#2A3150] shadow-2xl"
    : "bg-gradient-to-b from-white to-gray-50 border-gray-200 shadow-xl";

  const textClass = isDark ? "text-white" : "text-gray-800";
  const borderClass = isDark ? "border-[#2A3150]/60" : "border-gray-200";

  return (
    <div className={`border rounded-[16px] overflow-hidden flex flex-col ${bgClass} ${className}`}>
      <div className={`px-5 py-4 flex justify-between items-center border-b ${borderClass}`}>
        <h2 className={`${textClass} font-bold tracking-wide text-lg`}>{title}</h2>
        {headerRight && <div>{headerRight}</div>}
      </div>
      <div className="flex-1 overflow-y-auto p-5 custom-scrollbar">
        {children}
      </div>
    </div>
  );
};

export default DashboardCard;
