import json
import logging
from logging.handlers import RotatingFileHandler


class JsonFormatter(logging.Formatter):
    def format(self,record):
        return json.dumps({'time':self.formatTime(record),'level':record.levelname,
                           'event':record.getMessage(),'request_id':getattr(record,'request_id',None),
                           'error_type':getattr(record,'error_type',None),'error_frames':getattr(record,'error_frames',None)})


def configure_logging(root,component='application'):
    logger=logging.getLogger('transfer_desk.'+component)
    filename=str(root/(component+'.log'))
    if not any(getattr(h,'baseFilename','')==filename for h in logger.handlers):
        handler=RotatingFileHandler(filename,maxBytes=5*1024*1024,backupCount=5,encoding='utf-8')
        handler.setFormatter(JsonFormatter());logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    return logger
