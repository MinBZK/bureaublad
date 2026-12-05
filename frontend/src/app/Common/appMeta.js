import {
  AppstoreOutlined,
  AudioOutlined,
  BookOutlined,
  CalendarOutlined,
  CheckSquareOutlined,
  CloudOutlined,
  CommentOutlined,
  ContactsOutlined,
  FileTextOutlined,
  FolderOpenOutlined,
  MailOutlined,
  MessageOutlined,
  ProjectOutlined,
  VideoCameraOutlined,
} from "@ant-design/icons";

const APP_ICONS = {
  calendar: CalendarOutlined,
  conversation: MessageOutlined,
  contacts: ContactsOutlined,
  docs: FileTextOutlined,
  dictaphone: AudioOutlined,
  drive: CloudOutlined,
  email: MailOutlined,
  matrix: CommentOutlined,
  meet: VideoCameraOutlined,
  ocs: FolderOpenOutlined,
  projects: ProjectOutlined,
  task: CheckSquareOutlined,
  wiki: BookOutlined,
};

export const appIcon = (app) => APP_ICONS[app?.id] || AppstoreOutlined;
